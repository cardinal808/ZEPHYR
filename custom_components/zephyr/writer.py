"""Sends commands to the sets in live mode (PLAN-M4b §2.1).

Per set a short queue: a new command replaces the power or standby commands still
waiting (the newest wins), while a write is in flight the next one waits for it. A
waiting setting (SOC limits, ``gridReverse``) is never replaced: it cannot share a
command with a power setpoint (``smartMode`` 0 against 1), so it is written first and
the power command after it (audit #1). A failed write is not retried here; the next
control step sends the current setpoint, and the engine checks the SOC limits again. The one
exception is a limit command without an answer (issue #585): the set may have applied it, so it
is kept as an *uncertain* own command and sent once more after ``RETRY_AFTER``.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_call_later

from .const import LOGGER
from .coordinator import SetCoordinator
from .core.client import ZendureConnectionError, ZendureTimeout

HOUR = 3600.0
SETTING_KEYS = frozenset({"minSoc", "socSet", "gridReverse"})
"""A command with one of these is a setting a later power command does not replace."""


RETRY_AFTER = 2.0
"""Issue #585: a limit command without an answer is sent once more after this many seconds."""
RETRY_KIND = "retry"
"""The kind of the repeated command: no counter of its own (the first send was counted)."""
UNCERTAIN_ERRORS = (ZendureTimeout, ZendureConnectionError)
"""No answer: the set may have carried the command out. A refusal (``ValueError``, an unusable
answer) is not uncertain."""


def _is_setting(props: Mapping[str, int]) -> bool:
    return not SETTING_KEYS.isdisjoint(props)


def _prune(events: deque[float], now: float) -> None:
    while events and now - events[0] > 24 * HOUR:
        events.popleft()


@dataclass(slots=True)
class WriteStats:
    ok: deque[float] = field(default_factory=deque)
    failed: deque[float] = field(default_factory=deque)
    last_error: str | None = None
    last_duration: float | None = None
    timeouts: deque[float] = field(default_factory=deque)
    """Issue #585: limit commands without an answer (kept as uncertain own commands)."""
    uncertain_matches: deque[float] = field(default_factory=deque)
    """Reports that showed an uncertain own command: the set had carried it out after all."""
    smartmode_reverted: deque[float] = field(default_factory=deque)
    """Times the set fell back to ``smartMode`` 0 while ZEPHYR's last command was in RAM
    (PLAN-M4b §2.7): once per fall-back, not per report until ZEPHYR wrote again."""

    def add(self, events: deque[float], at: float) -> None:
        """Record an event and drop those older than a day: the counts cover 24 h, and without
        this the lists only shrank when the diagnostics were opened (audit: a slow memory leak)."""
        events.append(at)
        _prune(events, at)

    def snapshot(self, now: float) -> dict[str, object]:
        for events in (self.ok, self.failed, self.smartmode_reverted, self.timeouts, self.uncertain_matches):
            _prune(events, now)
        return {
            "ok_24h": len(self.ok),
            "failed_24h": len(self.failed),
            "failed_1h": sum(1 for t in self.failed if now - t <= HOUR),
            "last_error": self.last_error,
            "last_duration_s": None if self.last_duration is None else round(self.last_duration, 2),
            "smartmode_reverted_24h": len(self.smartmode_reverted),
            "smartmode_reverted_1h": sum(1 for t in self.smartmode_reverted if now - t <= HOUR),
            "timeouts_24h": len(self.timeouts),
            "uncertain_matches_24h": len(self.uncertain_matches),
        }


class SetWriter:
    """Writes to one set; at most one request at a time."""

    def __init__(self, hass: HomeAssistant, coordinator: SetCoordinator, on_done: Callable[[], None] | None = None) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.stats = WriteStats()
        self._queue: list[tuple[dict[str, int], list[str]]] = []
        self._lock = asyncio.Lock()
        """One write to the set at a time (audit): ``send_now`` and the queue both go through it,
        so a newer command cannot overtake an older one on the way to the set."""
        self.last_props: dict[str, int] | None = None
        """The last command written successfully, and when (for checks against the reports)."""
        self.last_at: float | None = None
        self.last_limits: dict[str, int] | None = None
        """The last command with both limits (power or standby), and when: what the set's
        reported limits are checked against. A command without limits (SOC limits,
        ``gridReverse``) leaves it, so another system writing limits afterwards is still seen
        (scan #3)."""
        self.limits_at: float | None = None
        self.last_ac_mode: int | None = None
        """acMode of ZEPHYR's last command that set it (scan #4: a second signal for another system)."""
        self.ac_mode_at: float | None = None
        self.limits_before: tuple[int, int] | None = None
        """The limits (in, out) the set reported when the last command was written: while the set
        still shows these, it has not applied the command yet (a start from 0 W takes 9-17 s)."""
        self.recent: deque[tuple[float, int, int]] = deque(maxlen=6)
        """The last limits written (monotonic time, in, out): a set that reports an earlier one of
        these is still catching up with ZEPHYR, not following another controller."""
        self.uncertain: deque[tuple[float, int, int]] = deque(maxlen=6)
        """Issue #585: limits written without an answer (monotonic time, in, out). The set may
        have carried them out; a report showing one is ZEPHYR's own, like ``recent``."""
        self._uncertain_props: dict[float, dict[str, int]] = {}
        """The whole uncertain commands by their time (acMode too), for ``adopt_uncertain``."""
        self._retry: Callable[[], None] | None = None
        self.may_retry: Callable[[], bool] = lambda: True
        """Whether a retry may still be sent (control sets it: only while live)."""
        self._task: asyncio.Task[None] | None = None
        self._on_done = on_done
        self.on_written: Callable[[list[str]], None] | None = None
        """Called with the command's kinds once the set accepted a queued command (counters)."""
        self.on_superseded: Callable[[list[str]], None] | None = None
        """Called with the kinds of a queued command a newer one replaced before it was sent."""

    def own_limits(self) -> list[tuple[float, int, int]]:
        """ZEPHYR's own recent limit commands: the confirmed ones and the uncertain ones."""
        return [*self.recent, *self.uncertain]

    def assume_adopted(self, props: Mapping[str, int], at: float) -> None:
        """OPDRACHT-mix3000-nacht-zon §6.3: ZEPHYR took a still set over without writing to it; its
        state then counts as ZEPHYR's last command, so a set that later changes its limits by
        itself (a restart that brings back an old limit) is checked like any other."""
        self.last_props = dict(props)
        self.last_at = at
        self.last_limits = dict(props)
        self.limits_at = at
        self.limits_before = None

    def newest_uncertain(self) -> tuple[float, int, int] | None:
        """The last limits written without an answer, if newer than the last confirmed ones."""
        if not self.uncertain:
            return None
        newest = self.uncertain[-1]
        return newest if self.limits_at is None or newest[0] > self.limits_at else None

    def adopt_uncertain(self, input_limit: int, output_limit: int) -> bool:
        """OPDRACHT-tweede-regelaar-na-wifi-herstel §6: the set shows an uncertain own command, so
        it carried it out: from now on it is the last command (``last_limits``, ``limits_at``, its
        acMode), as if the answer had come. Only a command newer than the last confirmed one."""
        match = next(
            (u for u in reversed(self.uncertain) if (u[1], u[2]) == (input_limit, output_limit)),
            None,
        )
        if match is None or (self.limits_at is not None and match[0] <= self.limits_at):
            return False
        at = match[0]
        props = self._uncertain_props.get(at, {"inputLimit": input_limit, "outputLimit": output_limit})
        self.last_limits = dict(props)
        self.limits_at = at
        self.limits_before = None
        self.recent.append((at, input_limit, output_limit))
        if "acMode" in props:
            self.last_ac_mode, self.ac_mode_at = props["acMode"], at
        self.uncertain = deque((u for u in self.uncertain if u[0] > at), maxlen=self.uncertain.maxlen)
        self._uncertain_props = {t: p for t, p in self._uncertain_props.items() if t > at}
        self._cancel_retry()  # done: no need to send it once more
        return True

    def uncertain_at(self) -> float | None:
        """When the last uncertain limit command was sent, or None."""
        return self.uncertain[-1][0] if self.uncertain else None

    def send(self, props: Mapping[str, int], kinds: Sequence[str] = ()) -> None:
        """Queue a command; replaces the waiting power and standby commands, not a waiting setting."""
        self._cancel_retry()  # a newer command: no need to repeat the uncertain one
        self._drop_pending(keep_settings=True)
        self._queue.append((dict(props), list(kinds)))
        if self._task is None or self._task.done():
            self._task = self.hass.async_create_background_task(self._run(), f"zephyr write set {self.coordinator.number}")

    @property
    def pending(self) -> list[dict[str, int]]:
        """The commands still waiting (tests, diagnostics)."""
        return [props for props, _ in self._queue]

    async def send_now(self, props: Mapping[str, int]) -> bool:
        """Write and wait (shutdown, leaving live mode, test command). Returns success."""
        self._cancel_retry()
        if self._task is not None and not self._task.done():
            self._drop_pending(keep_settings=False)
            await asyncio.wait([self._task])
        return await self._write(dict(props))

    def _drop_pending(self, keep_settings: bool) -> None:
        kept: list[tuple[dict[str, int], list[str]]] = []
        for props, kinds in self._queue:
            if keep_settings and _is_setting(props):
                kept.append((props, kinds))
            elif kinds and kinds != [RETRY_KIND] and self.on_superseded is not None:
                self.on_superseded(kinds)
        self._queue = kept

    def _cancel_retry(self) -> None:
        if self._retry is not None:
            self._retry()
            self._retry = None

    def _schedule_retry(self, props: dict[str, int]) -> None:
        """Issue #585: send the uncertain command once more, unless a newer one came meanwhile."""
        self._cancel_retry()

        def retry(_now: object) -> None:
            self._retry = None
            if self._queue or (self._task is not None and not self._task.done()) or not self.may_retry():
                return  # a newer command is on its way, or ZEPHYR no longer writes
            LOGGER.debug("Set %s: sending the unanswered command again", self.coordinator.number)
            self._queue.append((dict(props), [RETRY_KIND]))
            self._task = self.hass.async_create_background_task(self._run(), f"zephyr write set {self.coordinator.number}")

        self._retry = async_call_later(self.hass, RETRY_AFTER, retry)

    def close(self) -> None:
        """No more writes from this writer (unload, a new control): drop a pending retry."""
        self._cancel_retry()

    async def _run(self) -> None:
        while self._queue:
            props, kinds = self._queue.pop(0)
            is_retry = kinds == [RETRY_KIND]
            kinds = [] if is_retry else kinds
            if await self._write(props, retry=is_retry) and kinds and self.on_written is not None:
                self.on_written(kinds)

    async def _write(self, props: dict[str, int], retry: bool = False) -> bool:
        started = time.monotonic()
        data = self.coordinator.data
        report = data.report if data is not None else None
        before = (report.input_limit, report.output_limit) if report is not None else None
        try:
            async with self._lock:
                await self.coordinator.client.write(self.coordinator.serial, props)
        except Exception as err:  # audit: any failure is a failed write, never the end of the queue
            self.stats.add(self.stats.failed, time.monotonic())
            self.stats.last_error = f"{type(err).__name__}: {err}"
            LOGGER.warning("Write to set %s failed: %s", self.coordinator.number, err)
            if isinstance(err, UNCERTAIN_ERRORS) and "inputLimit" in props and "outputLimit" in props:
                # Issue #585: no answer is not "not done". Keep it as ZEPHYR's own (uncertain) and
                # send it once more; a retry that gets no answer either is not repeated.
                at = time.monotonic()
                self.stats.add(self.stats.timeouts, at)
                self.uncertain.append((at, props["inputLimit"], props["outputLimit"]))
                kept = {u[0] for u in self.uncertain}
                self._uncertain_props = {t: p for t, p in self._uncertain_props.items() if t in kept}
                self._uncertain_props[at] = dict(props)
                if not retry:
                    self._schedule_retry(props)
            ok = False
        else:
            self.stats.add(self.stats.ok, time.monotonic())
            self.stats.last_error = None
            self.last_props = props
            self.last_at = time.monotonic()
            if "inputLimit" in props and "outputLimit" in props:
                if props != self.last_limits:
                    self.limits_before = before
                self.last_limits = props
                self.limits_at = self.last_at
                self.recent.append((self.last_at, props["inputLimit"], props["outputLimit"]))
            if "acMode" in props:
                self.last_ac_mode, self.ac_mode_at = props["acMode"], self.last_at
            ok = True
        self.stats.last_duration = time.monotonic() - started
        if self._on_done is not None:
            self._on_done()
        return ok
