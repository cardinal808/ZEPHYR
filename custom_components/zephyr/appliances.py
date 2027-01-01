"""Planned appliances in Home Assistant (B36, SPEC-geplande-verbruikers).

Each appliance is a subentry (name, kind, optional smart-plug power sensor, standard window).
ZEPHYR learns its profile from the plug (recorder history at start, then live), keeps the
announced runs in a store, gives them to the planner, and shows the advised start.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections import deque
from collections.abc import Callable, Collection, Mapping
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_APPLIANCE_AFTER_WASH,
    CONF_APPLIANCE_DURATION,
    CONF_APPLIANCE_ENERGY,
    CONF_APPLIANCE_FROM,
    CONF_APPLIANCE_KIND,
    CONF_APPLIANCE_NAME,
    CONF_APPLIANCE_PARTS,
    CONF_APPLIANCE_PLANNABLE,
    CONF_APPLIANCE_POWER,
    CONF_APPLIANCE_RUN_KWH,
    CONF_APPLIANCE_RUN_MINUTES,
    CONF_APPLIANCE_SETS_BREAKER,
    CONF_APPLIANCE_TIME,
    CONF_APPLIANCE_TIME_FROM,
    CONF_APPLIANCE_TIME_MODE,
    CONF_APPLIANCE_UNTIL,
    DOMAIN,
    EVENT_APPLIANCE_PLAN_CHANGED,
    EVENT_APPLIANCE_START,
    LOGGER,
    TIME_MODES,
)
from .consumer_store import appliance_subentries
from .core.aircos import AircoConfig, appliance_doubles, normal_breaker
from .core.appliances import (
    CONFIRM_S,
    DAYPARTS,
    DRYERS,
    HEATING_W,
    OTHER,
    PARTS_HORIZON,
    RUNS_KEPT,
    WAIT_MIN_S,
    WAIT_MIN_W,
    WASHER,
    PlannedRun,
    Run,
    RunMeter,
    base_power,
    default_profile,
    detect_runs,
    due_starts,
    filled_profile,
    hourly_energy,
    judge_run,
    learned_profile,
    merge_runs,
    not_before_for,
    off_minutes_for,
    parts_from_window,
    quarter_energy,
    ready_window,
    run_profile,
    run_threshold,
    standard_window,
    starting,
)
from .core.program_counter import counter_runs

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry, ConfigSubentry

STORAGE_VERSION = 1
HISTORY_DAYS = 10
RUNNING_W = 5.0
OFF_S = 5 * 60.0
"""A run ends after this long below the threshold (as the run detection): a pause in a programme is no end."""
BASE_LOAD_AFTER = timedelta(days=7)
"""An appliance of kind *other* without a run after this long is base load (§4.2.4)."""


NO_PLUG_SHARE = 0.5
"""Share of a planned run without a plug that the planner adds on top of the house profile."""


class Appliance:
    """One configured appliance."""

    def __init__(self, subentry: ConfigSubentry) -> None:
        data = subentry.data
        self.id = subentry.subentry_id
        self.name: str = data.get(CONF_APPLIANCE_NAME) or subentry.title
        self.kind: str = data.get(CONF_APPLIANCE_KIND, OTHER)
        self.power_entity: str | None = data.get(CONF_APPLIANCE_POWER) or None
        self.energy_entity: str | None = data.get(CONF_APPLIANCE_ENERGY) or None
        kwh, minutes = data.get(CONF_APPLIANCE_RUN_KWH), data.get(CONF_APPLIANCE_RUN_MINUTES)
        self.run_kwh: float | None = float(kwh) if isinstance(kwh, (int, float)) and kwh > 0 else None
        self.run_minutes: int | None = int(minutes) if isinstance(minutes, (int, float)) and minutes > 0 else None
        """IDEE-apparaat-zonder-vermogenssensor: filled in; the planner uses it while nothing is learned."""
        self.duration_entity: str | None = data.get(CONF_APPLIANCE_DURATION) or None
        """OPDRACHT-apparaat-duur: an entity with the chosen program's duration (a duration sensor, or
        a *finished at* timestamp), read when a run is planned; empty: the profile's own length."""
        self.sets_breaker: str | tuple[str, ...] | None = normal_breaker(data.get(CONF_APPLIANCE_SETS_BREAKER))
        """Z8d: on the sets' breaker (only with a power sensor): counted off the sets' charging room."""
        self.voltage_entity: str | None = None
        """Its energy counter, optional (shown and kept; also used to recognise a large consumer on it)."""
        self.window_from: str = data.get(CONF_APPLIANCE_FROM) or ""
        self.window_until: str = data.get(CONF_APPLIANCE_UNTIL) or "20:00"
        self.parts: list[str] = [p for p in data.get(CONF_APPLIANCE_PARTS) or [] if p in DAYPARTS]
        """Parts of the day a run may lie in (29-11); empty: the old window from–until."""
        after = data.get(CONF_APPLIANCE_AFTER_WASH, False)
        self.after_washer_id: str | None = after if isinstance(after, str) and after else None
        """The washer this dryer follows; None with the old flag: any washer."""
        self.after_washer: bool = bool(after)
        """Dryer: planned along, once after the last wash, whenever the (or that) washing machine is planned."""
        self.plannable: bool = self.kind != OTHER or bool(data.get(CONF_APPLIANCE_PLANNABLE, False))
        """Planned per run (with the button, its use apart from the house). *Other* only when chosen."""
        mode = data.get(CONF_APPLIANCE_TIME_MODE)
        self.time_mode: str | None = mode if mode in TIME_MODES else None
        """OPDRACHT-ui-verbruikers-een-lijst: when the run goes; None: the parts of the day or the window."""
        self.time: str | None = data.get(CONF_APPLIANCE_TIME) or None
        self.time_from: str | None = (data.get(CONF_APPLIANCE_TIME_FROM) or None) if self.time_mode == "ready" else None
        """OPDRACHT-apparaat-niet-voor-backend: *Niet vóór* (only with *Klaar om*)."""
        if self.time_mode is not None:
            self.parts = []  # the time mode replaces the parts of the day
        self.runs: list[Run] = []
        self.samples: list[tuple[datetime, float]] = []
        self.counter_readings: list[tuple[datetime, float | None]] = []
        """28-12: the energy counter's readings when there is no plug (``core.program_counter``)."""
        self.counter_running: datetime | None = None
        """The start of the programme the energy counter shows running, or None."""
        self.power_w: float | None = None
        self.power_since: datetime | None = None
        self.meter = RunMeter()
        """Counts the plug's energy only in real runs (not the pulses of a tap on the same plug)."""
        self.base_w = 0.0
        """The plug's base (10th percentile over time); a run is above base + 5 W (§4.2.2)."""
        self.since: datetime | None = None
        """When ZEPHYR first saw this appliance (for *base load* after 7 days)."""
        self.above_since: datetime | None = None
        self.below_since: datetime | None = None
        self.low_since: datetime | None = None
        """Since when the plug draws a little (2 W up to the threshold): waiting for a delayed start."""
        self.confirmed = False
        """In a run: above the threshold for ``CONFIRM_S`` or once at ``HEATING_W``; ends after 5
        minutes below it (a pause in a programme is no end)."""

    def window(self, now: datetime) -> tuple[datetime, datetime]:
        """Where a run planned with the button may lie: the next 24 hours within the chosen
        parts of the day, or the old window from–until."""
        if self.time_mode == "cheapest" or (self.time_mode is not None and not self.time):
            return now, now + PARTS_HORIZON
        if self.time_mode == "ready" and self.time:
            # A *Klaar om* the run can no longer make today counts as passed: the next one.
            return ready_window(now, self.time_from, self.time, len(self.profile()))
        if self.time_mode == "start" and self.time:
            # A fixed start: ZEPHYR counts with it but chooses nothing (window = the run itself).
            _, start = standard_window(now, "", self.time)  # the next time it is that time
            return start, start + timedelta(minutes=max(len(self.profile()), 1))
        if self.parts:
            return now, now + PARTS_HORIZON
        return standard_window(now, self.window_from, self.window_until)

    def setting_key(self) -> str:
        """The *Wanneer* setting as one value, kept with a planned run (OPDRACHT-zephyr-api-plan-snelheid §2)."""
        return "|".join(
            (self.time_mode or "", self.time or "", self.time_from or "", ",".join(self.parts), self.window_from, self.window_until)
        )

    def start_window(self, now: datetime) -> tuple[datetime, datetime, datetime | None]:
        """The window and, with *Starten om*, the fixed start: the run goes exactly then."""
        start, end = self.window(now)
        return start, end, start if self.time_mode == "start" and self.time else None

    @property
    def plan_mode(self) -> str:
        """``run`` (planned per run) or ``none`` (part of the house use)."""
        return "run" if self.plannable else "none"

    def when(self) -> dict[str, str | None]:
        """``time_mode`` and ``time`` as the panel shows them; from the old parts or window when not set:
        the end of the window or the last part of the day → ``ready``; none → ``cheapest``."""
        if self.time_mode is not None:
            return {
                "time_mode": self.time_mode,
                "time": self.time[:5] if self.time else None,
                "time_from": self.time_from[:5] if self.time_from else None,
            }
        if self.parts:
            ends = {"morning": "12:00", "afternoon": "18:00", "evening": "23:59", "night": "07:00"}
            last = [p for p in ("night", "morning", "afternoon", "evening") if p in self.parts][-1]
            return {"time_mode": "ready", "time": ends[last]}
        if self.window_until:
            return {"time_mode": "ready", "time": self.window_until[:5]}
        return {"time_mode": "cheapest", "time": None}

    @property
    def threshold(self) -> float:
        return run_threshold(self.kind, self.base_w)

    def observe(self, watts: float, when: datetime) -> None:
        """A new plug reading (OPDRACHT-apparaat-uitgestelde-start): above the threshold, below
        it, or a little (a display waiting for a delayed start)."""
        if watts > self.threshold:
            self.above_since = self.above_since or when
            self.below_since = self.low_since = None
            if watts >= HEATING_W:
                self.confirmed = True
        else:
            self.above_since = None
            self.below_since = self.below_since or when
            self.low_since = (self.low_since or when) if watts >= WAIT_MIN_W else None

    @property
    def counts_runs(self) -> bool:
        """No plug, but an energy counter: the runs come from the counter (28-12)."""
        return self.power_entity is None and self.energy_entity is not None

    def running_at(self, now: datetime) -> bool | None:
        if self.counts_runs:
            return self.counter_running is not None
        if self.power_entity is None or self.power_w is None:
            return None
        if self.above_since is not None and (now - self.above_since).total_seconds() >= CONFIRM_S:
            self.confirmed = True
        if self.confirmed and self.below_since is not None and (now - self.below_since).total_seconds() > off_minutes_for(self.kind) * 60:
            self.confirmed = False
        return self.confirmed

    @property
    def running(self) -> bool | None:
        return self.running_at(dt_util.utcnow())

    def waiting_at(self, now: datetime, planned: bool) -> bool:
        """Waiting for a delayed start: a run planned, not running, 2 W up to the threshold for 10 min."""
        return planned and not self.running_at(now) and self.low_since is not None and (now - self.low_since).total_seconds() >= WAIT_MIN_S

    @property
    def counted_runs(self) -> int:
        return sum(1 for r in self.runs if r.counted)

    def base_load(self, now: datetime) -> bool:
        """Kind *other*, always on and no run in 7 days: it is part of the house's base use (§4.2.4)."""
        return (
            self.kind == OTHER
            and not self.plannable
            and self.power_entity is not None
            and self.counted_runs == 0
            and self.since is not None
            and now - self.since >= BASE_LOAD_AFTER
            and (self.power_w or 0.0) > RUNNING_W
        )

    def set_base(self, samples: list[tuple[datetime, float]]) -> None:
        self.base_w = base_power(samples)
        self.meter.on_w = self.threshold

    def profile(self) -> list[float]:
        return (
            learned_profile(self.runs[-RUNS_KEPT:])
            or filled_profile(self.kind, self.run_kwh, self.run_minutes)
            or default_profile(self.kind)
        )

    @property
    def profile_source(self) -> str:
        """``learned`` (from the plug), ``filled`` (kWh and duration filled in) or ``default`` (the kind's)."""
        if learned_profile(self.runs[-RUNS_KEPT:]):
            return "learned"
        return "filled" if self.run_kwh or self.run_minutes else "default"


MAX_WAITING: Final = 5
PLAN_LOG: Final = 50
"""Choices kept for the diagnostics (in memory): enough for a night of moves (§3; 10 lost them)."""
"""Runs of one appliance that may wait in the plan (``plan_appliance`` allows 5 at once)."""


def _started(run: PlannedRun) -> bool:
    """ZEPHYR said "start now" for it: such a run stays when the appliance is planned again. A run
    whose chosen start just passed but was not signalled yet is still only a plan."""
    return run.signalled_at is not None


class ApplianceManager:
    """Appliances, their learned runs and the planned runs of one ZEPHYR entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
        self.hass = hass
        self.entry = entry
        self.appliances: dict[str, Appliance] = {s.subentry_id: Appliance(s) for s in appliance_subentries(entry)}
        self.planned: list[PlannedRun] = []
        self.plan_log: deque[dict[str, Any]] = deque(maxlen=PLAN_LOG)
        self._logged: dict[int, tuple[Any, ...]] = {}
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.appliances")
        self._listeners: list[Callable[[], None]] = []
        self._on_change: Callable[[], None] | None = None
        self.revision = 0
        self._energy_kwh = 0.0
        self._double_kwh: dict[str, float] = {}
        """kWh per large consumer of the appliances that are also one (not from the battery)."""
        self._doubles: tuple[float, dict[str, AircoConfig]] | None = None
        self._history: asyncio.Task[None] | None = None
        self._starting: set[str] = set()
        self._running: dict[str, bool | None] = {}
        self._scanned: dict[str, str] = {}
        """Per appliance the plug whose recorder history was read (OPDRACHT-snelle-opstart §3)."""
        self._fired: dict[str, tuple[Any, ...]] = {}
        """Per appliance what the last ``zephyr_appliance_plan_changed`` said."""
        """Goes up with every change, so the panel knows when to fetch again."""

    # --- start, store ------------------------------------------------------------------

    async def async_start(self, on_change: Callable[[], None]) -> Callable[[], None]:
        """Load the store, learn from the recorder, listen to the plugs."""
        self._on_change = on_change
        stored = await self._store.async_load() or {}
        tidied = False
        self.planned = [PlannedRun.from_dict(p) for p in stored.get("planned") or [] if p.get("appliance") in self.appliances]
        rebuilt = self._follow_settings(dt_util.now())
        for appliance_id, runs in (stored.get("runs") or {}).items():
            if appliance_id in self.appliances:
                appliance = self.appliances[appliance_id]
                # Judged again: runs stored before 0.8.171 were all counted (§4.2.2). Overlapping
                # runs from earlier readings of the history become one (OPDRACHT-herstart-standby §4.2.2).
                loaded = [judge_run(Run.from_dict(r), appliance.kind) for r in runs]
                appliance.runs = merge_runs(loaded, appliance.kind)[-RUNS_KEPT:]
                if len(appliance.runs) < len(loaded[-RUNS_KEPT:]):
                    tidied = True
        now = dt_util.utcnow()
        for appliance_id, since in (stored.get("since") or {}).items():
            if appliance_id in self.appliances:
                self.appliances[appliance_id].since = datetime.fromisoformat(since)
        for appliance in self.appliances.values():
            appliance.since = appliance.since or now
        if tidied or rebuilt:
            self._save()
        # OPDRACHT-snelle-opstart §3: a plug whose history was read before (same entity) is not
        # read again at every reload; its base power is kept with it.
        scanned = stored.get("scanned") or {}
        for appliance_id, base in (stored.get("base") or {}).items():
            known_one = self.appliances.get(appliance_id)
            if known_one is not None and scanned.get(appliance_id) == known_one.power_entity and base is not None:
                known_one.base_w = float(base)
                known_one.meter.on_w = known_one.threshold
        self._scanned = {k: v for k, v in scanned.items() if k in self.appliances}
        unsubs: list[Callable[[], None]] = []
        plugs = [a.power_entity for a in self.appliances.values() if a.power_entity]
        for appliance in self.appliances.values():
            state = self.hass.states.get(appliance.power_entity) if appliance.power_entity else None
            if state is not None and (watts := _watts(state.state)) is not None:
                appliance.power_w, appliance.power_since = watts, dt_util.utcnow()
                appliance.observe(watts, state.last_changed)
        if plugs:
            unsubs.append(async_track_state_change_event(self.hass, plugs, self._plug_changed))
            new = [a for a in self.appliances.values() if a.power_entity and self._scanned.get(a.id) != a.power_entity]
            if new:
                self._history = self.hass.async_create_background_task(self._learn_history(new), "zephyr: appliance history")
        # 28-12: an appliance without a plug but with an energy counter learns its runs from it.
        counting = [a for a in self.appliances.values() if a.counts_runs]
        if counting:
            for appliance in counting:
                state = self.hass.states.get(appliance.energy_entity or "")
                if state is not None:
                    appliance.counter_readings.append((state.last_changed, _watts(state.state)))
            entities = sorted({a.energy_entity for a in counting if a.energy_entity})
            unsubs.append(async_track_state_change_event(self.hass, entities, self._counter_changed))
            unread = [a for a in counting if self._scanned.get(a.id) != a.energy_entity]
            if unread:
                self.hass.async_create_background_task(self._learn_counter_history(unread), "zephyr: appliance counters")
        unsubs.append(async_track_time_interval(self.hass, self._tidy, timedelta(minutes=1)))

        def stop() -> None:
            for unsub in unsubs:
                unsub()
            if self._history is not None and not self._history.done():
                self._history.cancel()

        return stop

    async def async_flush(self) -> None:
        """Write now (unload, reload): a save waiting on its delay would be lost, and the next
        start would read the plugs' history again."""
        await self._store.async_save(self._data())

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    def _data(self) -> dict[str, Any]:
        return {
            "planned": [p.as_dict() for p in self.planned],
            "runs": {a.id: [r.as_dict() for r in a.runs[-RUNS_KEPT:]] for a in self.appliances.values()},
            "since": {a.id: a.since.isoformat() for a in self.appliances.values() if a.since is not None},
            "scanned": dict(self._scanned),
            "base": {a.id: a.base_w for a in self.appliances.values() if a.id in self._scanned},
        }

    def rename(self, appliance_id: str, name: str) -> bool:
        """Audit 2.6: a new name applies live (panel, plan, device name); no reload. False when the
        appliance is not loaded (the caller reloads then)."""
        appliance = self.appliances.get(appliance_id)
        if appliance is None:
            return False
        appliance.name = name
        from homeassistant.helpers import device_registry as dr

        from .const import DOMAIN
        from .registry_compat import device_by_identifier

        registry = dr.async_get(self.hass)
        device = device_by_identifier(registry, (DOMAIN, appliance_id), self.entry.entry_id)
        if device is not None:
            registry.async_update_device(device.id, name=name)
        self._changed(replan=False)
        return True

    def _changed(self, replan: bool = True) -> None:
        self.revision += 1
        self._fire_plan_changed()
        for listener in list(self._listeners):
            listener()
        if replan and self._on_change is not None:
            self._on_change()

    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    # --- learning ----------------------------------------------------------------------

    async def _learn_history(self, appliances: list[Appliance]) -> None:
        """Runs from the recorder (raw history of the last days), for plugs not read before.

        OPDRACHT-snelle-opstart §3: one recorder job for all plugs, without attributes (plugs that
        report every few seconds give hundreds of thousands of states over 10 days)."""
        try:
            from homeassistant.components.recorder.history import get_significant_states
            from homeassistant.helpers.recorder import get_instance
        except ImportError:  # pragma: no cover - recorder not available
            return
        start = dt_util.utcnow() - timedelta(days=HISTORY_DAYS)
        entities = sorted({a.power_entity for a in appliances if a.power_entity})
        try:
            history = await get_instance(self.hass).async_add_executor_job(
                lambda: get_significant_states(
                    self.hass, start, None, entities, significant_changes_only=False, minimal_response=True, no_attributes=True
                )
            )
        except Exception as err:
            LOGGER.debug("Appliances: no history (%s)", err)
            return
        for appliance in appliances:
            entity = appliance.power_entity
            if not entity:
                continue
            samples: list[tuple[datetime, float]] = []
            for state in history.get(entity, []):
                at, w = _changed_at(state), _watts(_state_of(state))
                if at is not None and w is not None:
                    samples.append((at, w))
            if samples:
                samples.append((dt_util.utcnow(), samples[-1][1]))  # the last state holds until now
                appliance.set_base(samples)
            known = {r.start for r in appliance.runs}
            found = detect_runs(samples, kind=appliance.kind, window_start=start)
            new = [r for r in found if r.start not in known]
            if new:
                appliance.runs = merge_runs(appliance.runs + new, appliance.kind)[-RUNS_KEPT:]
                LOGGER.debug("Appliance %s: %d runs from the recorder", appliance.name, len(new))
            self._scanned[appliance.id] = entity
        self._save()
        self._changed()

    async def _learn_counter_history(self, appliances: list[Appliance]) -> None:
        """Runs from the recorder's history of the energy counters (as for the plugs, once)."""
        try:
            from homeassistant.components.recorder.history import get_significant_states
            from homeassistant.helpers.recorder import get_instance
        except ImportError:  # pragma: no cover - recorder not available
            return
        start = dt_util.utcnow() - timedelta(days=HISTORY_DAYS)
        entities = sorted({a.energy_entity for a in appliances if a.energy_entity})
        try:
            history = await get_instance(self.hass).async_add_executor_job(
                lambda: get_significant_states(
                    self.hass, start, None, entities, significant_changes_only=False, minimal_response=True, no_attributes=True
                )
            )
        except Exception as err:
            LOGGER.debug("Appliances: no counter history (%s)", err)
            return
        now = dt_util.utcnow()
        for appliance in appliances:
            readings = [
                (at, _watts(_state_of(state)))
                for state in history.get(appliance.energy_entity or "", [])
                if (at := _changed_at(state)) is not None
            ]
            runs, _running = counter_runs(readings, appliance.kind, now)
            known = {r.start for r in appliance.runs}
            new = [r for r in runs if r.start not in known]
            if new:
                appliance.runs = sorted([*appliance.runs, *new], key=lambda r: r.start)[-RUNS_KEPT:]
                LOGGER.debug("Appliance %s: %d runs from its energy counter", appliance.name, len(new))
            self._scanned[appliance.id] = appliance.energy_entity or ""
        self._save()
        self._changed()

    @callback
    def _counter_changed(self, event: Event[EventStateChangedData]) -> None:
        state = event.data["new_state"]
        if state is None:
            return
        for appliance in self.appliances.values():
            if appliance.counts_runs and appliance.energy_entity == state.entity_id:
                appliance.counter_readings.append((state.last_changed, _watts(state.state)))
                cutoff = dt_util.utcnow() - timedelta(hours=24)
                appliance.counter_readings = [r for r in appliance.counter_readings if r[0] >= cutoff]
                if self._counter_runs(appliance, dt_util.utcnow()):
                    self._save()
                    self._changed()

    def _counter_runs(self, appliance: Appliance, now: datetime) -> bool:
        """New finished runs and the running state from the counter; True when something changed."""
        runs, running = counter_runs(appliance.counter_readings, appliance.kind, now)
        changed = running != appliance.counter_running
        appliance.counter_running = running
        known = {r.start for r in appliance.runs}
        for run in runs:
            if run.start not in known:
                appliance.runs = sorted([*appliance.runs, run], key=lambda r: r.start)[-RUNS_KEPT:]
                self._consume(appliance.id, run.start)
                changed = True
        return changed

    @property
    def history_pending(self) -> bool:
        """The recorder history of a new plug is still being read."""
        return self._history is not None and not self._history.done()

    @callback
    def _plug_changed(self, event: Event[EventStateChangedData]) -> None:
        state = event.data["new_state"]
        if state is None:
            return
        for appliance in self.appliances.values():
            if appliance.power_entity != state.entity_id:
                continue
            watts = _watts(state.state)
            if watts is None:
                return
            was = appliance.running
            self._integrate(appliance, state.last_changed)
            appliance.power_w = watts
            appliance.observe(watts, state.last_changed)
            appliance.samples.append((state.last_changed, watts))
            cutoff = dt_util.utcnow() - timedelta(hours=12)
            appliance.samples = [s for s in appliance.samples if s[0] >= cutoff]
            if was != appliance.running:
                self._changed(replan=False)

    def doubles(self) -> dict[str, AircoConfig]:
        """OPDRACHT-apparaat-en-grote-verbruiker-dubbel: per appliance id the large consumer that
        measures the same (same entity or same HA device). Kept for a minute."""
        now = time.monotonic()
        if self._doubles is not None and now - self._doubles[0] < 60:
            return self._doubles[1]
        control = self.entry.runtime_data.control
        consumers = list(control.consumers) if control is not None else []
        plugs = {a.id: a.power_entity for a in self.appliances.values() if a.power_entity}
        counters = {a.id: a.energy_entity for a in self.appliances.values() if a.energy_entity}
        registry = er.async_get(self.hass)
        entities = {*plugs.values(), *counters.values(), *(e for c in consumers for e in (c.power_entity, *c.energy_entities) if e)}
        device_of = {e: entry.device_id for e in entities if (entry := registry.async_get(e)) is not None and entry.device_id}
        # By the plug first; an appliance with only an energy counter in common counts too.
        found = {**appliance_doubles(counters, consumers, device_of), **appliance_doubles(plugs, consumers, device_of)}
        self._doubles = (now, found)
        return found

    def excluded_double(self, appliance: Appliance) -> bool:
        """Also a large consumer the battery does not feed: its use is in ``excluded_kwh`` already."""
        consumer = self.doubles().get(appliance.id)
        return consumer is not None and consumer.not_from_battery

    def _apart(self, appliance: Appliance) -> bool:
        """Its use is learned apart from the house (B36): a plug on a dishwasher, washer or dryer.

        Not an appliance of kind *other*: those are often always on (router, fridge, TV), are not
        planned as runs, and their use belongs in the house profile. Taking it out made a tester's
        profile half the real use (OPDRACHT-tweeling-soc-profiel §1.2). Not one that is also a
        large consumer *not from the battery*: its use is in the excluded load already."""
        return bool(appliance.power_entity) and appliance.plannable and not self.excluded_double(appliance)

    def _integrate(self, appliance: Appliance, until: datetime) -> None:
        if appliance.power_w is not None and appliance.power_since is not None and until > appliance.power_since:
            kwh = appliance.meter.add(appliance.power_since, until, appliance.power_w)
            if self._apart(appliance):
                self._energy_kwh += kwh
            elif appliance.plannable and self.excluded_double(appliance):
                consumer = self.doubles()[appliance.id].id
                self._double_kwh[consumer] = self._double_kwh.get(consumer, 0.0) + kwh
        appliance.power_since = until

    async def async_history_ready(self, timeout: float = 30.0) -> None:
        """Wait (bounded) until the runs from the recorder are in, for the planner's first fill."""
        if self._history is not None and not self._history.done():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(self._history), timeout)

    def run_energy_per_hour(self) -> dict[datetime, float]:
        """kWh of the known runs (plugs only) per hour in UTC, for the planner's fill from the recorder."""
        return hourly_energy(run for a in self.appliances.values() if self._apart(a) for run in a.runs)

    def double_energy_per_hour(self, skip: Collection[str] = ()) -> dict[datetime, float]:
        """kWh of the known runs of appliances that are also an excluded large consumer, per hour
        in UTC: left out of the learned excluded profile, as the planned runs come on top.
        ``skip``: consumers left out as a whole already (linked to requests): not twice."""
        return hourly_energy(
            run
            for a in self.appliances.values()
            if a.plannable and self.excluded_double(a) and self.doubles()[a.id].id not in skip
            for run in a.runs
        )

    @property
    def plug_entities(self) -> list[str]:
        """Power sensors of the plugs whose use is left out of the house profile, sorted."""
        return sorted(a.power_entity for a in self.appliances.values() if a.power_entity and self._apart(a))

    def take_energy(self, now: datetime | None = None) -> float:
        """kWh the plugs used since the last call (the planner takes it every closed quarter)."""
        now = now or dt_util.utcnow()
        for appliance in self.appliances.values():
            self._integrate(appliance, now)
        energy, self._energy_kwh = self._energy_kwh, 0.0
        return energy

    def take_double_energy(self, skip: Collection[str] = ()) -> float:
        """kWh the appliances that are also an excluded large consumer used since the last call
        (after ``take_energy``, which integrates up to now). ``skip``: consumers left out as a whole
        already (linked to requests), so their runs are not taken out twice."""
        energy = sum(kwh for consumer, kwh in self._double_kwh.items() if consumer not in skip)
        self._double_kwh = {}
        return energy

    @callback
    def _tidy(self, now: datetime) -> None:
        """Close finished runs seen on the plugs; drop planned runs that ran or expired."""
        changed = False
        running_now = {a.id: a.running_at(now) for a in self.appliances.values()}
        if running_now != self._running:
            # Confirmed after 60 s, or ended after 5 min below the threshold: without a new reading.
            self._running = running_now
            self._changed(replan=False)
        for appliance in self.appliances.values():
            if appliance.counts_runs and self._counter_runs(appliance, now):
                changed = True
            if not appliance.samples:
                continue
            series = [*appliance.samples, (now, appliance.power_w or 0.0)]
            appliance.set_base(series)
            finished = [r for r in detect_runs(series, kind=appliance.kind) if r.start not in {x.start for x in appliance.runs}]
            # Only runs that ended (the series continues after them).
            for run in finished:
                if run.start + timedelta(minutes=run.minutes) < now - timedelta(minutes=5):
                    appliance.runs = merge_runs([*appliance.runs, run], appliance.kind)[-RUNS_KEPT:]
                    self._consume(appliance.id, run.start)
                    changed = True
        before = len(self.planned)
        self.planned = [p for p in self.planned if p.window_end > now]
        signalled = self._signal_starts(now)
        starting_now = {a for a in self.appliances if self.starting(a, now) is not None}
        if starting_now != self._starting:
            self._starting = starting_now
            changed = True
        if changed or signalled or len(self.planned) != before:
            self._save()
            self._changed(replan=changed or len(self.planned) != before)

    def _signal_starts(self, now: datetime) -> bool:
        """B36 automatic start: at the start of a planned run, say "start now" once (event and
        ``binary_sensor.zephyr_<appliance>_start``). The start is fixed from then on, so the plan
        does not move it any more; switching the appliance on is left to an automation."""
        due = due_starts(self.planned, now)
        signalled = False
        for run in due:
            appliance = self.appliances.get(run.appliance)
            if appliance is None or run.start is None:
                continue
            if self.busy_until(run.appliance, now, skip=run) is not None:
                # OPDRACHT-zephyr-api-appliance-plan-stability §1: a run told to start, or the
                # appliance itself, is still running: no second "start now" for the same appliance.
                LOGGER.info("Not starting %s yet: its previous run is still going", appliance.name)
                continue
            signalled = True
            run.signalled_at = now
            run.fixed_start = run.start
            minutes = int(run.details.get("minutes") or run.minutes or len(appliance.profile()))
            self.hass.bus.async_fire(
                EVENT_APPLIANCE_START,
                {
                    "appliance": appliance.name,
                    "appliance_id": appliance.id,
                    "kind": appliance.kind,
                    "start": run.start.isoformat(),
                    "finish": (run.start + timedelta(minutes=minutes)).isoformat(),
                    "done_before": run.window_end.isoformat(),
                },
            )
            LOGGER.info("Start %s now (planned start %s)", appliance.name, dt_util.as_local(run.start).strftime("%H:%M"))
        return signalled

    def busy_until(self, appliance_id: str, now: datetime, skip: PlannedRun | None = None) -> datetime | None:
        """Until when this appliance is taken (§1): the expected end of a run ZEPHYR told to start,
        and while its plug shows a run, at least the time it takes to see that run end. None: free."""
        appliance = self.appliances.get(appliance_id)
        if appliance is None:
            return None
        minutes = len(appliance.profile())
        ends = [
            p.start + timedelta(minutes=p.minutes or minutes)
            for p in self.planned
            if p is not skip and p.appliance == appliance_id and p.signalled_at is not None and p.start is not None
        ]
        if appliance.running_at(now):
            ends.append(now + timedelta(minutes=off_minutes_for(appliance.kind)))
        end = max(ends, default=None)
        return end if end is not None and end > now else None

    def starting(self, appliance_id: str, now: datetime | None = None) -> PlannedRun | None:
        return starting(self.planned, appliance_id, now or dt_util.utcnow())

    def _consume(self, appliance_id: str, started: datetime) -> None:
        """A run seen on the plug fulfils the first planned run of that appliance whose window it started in."""
        for index, planned in enumerate(self.planned):
            if planned.appliance == appliance_id and planned.window_start - timedelta(minutes=30) <= started <= planned.window_end:
                del self.planned[index]
                return

    # --- planning ----------------------------------------------------------------------

    def plan(
        self,
        appliance_id: str,
        runs: int = 1,
        start_after: datetime | None = None,
        done_before: datetime | None = None,
        fixed_start: datetime | None = None,
        replace: bool = False,
        minutes: int | None = None,
    ) -> list[PlannedRun]:
        """Announce runs; the window is the appliance's standard one unless given.

        ``replace``: these runs replace the appliance's runs that have not started (and the dryer
        runs planned along with a washer), so planning again changes the plan instead of adding to
        it. Without it they are added (the button: one wash more), at most ``MAX_WAITING`` waiting."""
        appliance = self.appliances[appliance_id]
        now = dt_util.now()
        if replace:
            self.planned = [p for p in self.planned if not self.replaceable(p, appliance_id, now)]
        added = self.new_runs(appliance_id, runs, start_after, done_before, fixed_start, minutes)
        self.planned.extend(added)
        if appliance.kind == WASHER:
            added += self._dryers_along(appliance_id, now)
        self._cap_waiting(appliance_id, now)
        self._save()
        self._changed()
        return added

    def _follow_settings(self, now: datetime) -> bool:
        """A run planned with another *Wanneer* setting than the appliance has now (changed after
        planning) is built again from the new one; a run told to start stays (OPDRACHT-zephyr-api-plan-snelheid §2)."""
        changed = False
        for run in self.planned:
            appliance = self.appliances.get(run.appliance)
            if appliance is None or run.signalled_at is not None or run.setting is None:
                continue
            setting = appliance.setting_key()
            if run.setting == setting:
                continue
            run.window_start, run.window_end, run.fixed_start = appliance.start_window(now)
            run.parts, run.setting, run.best_start, run.details = tuple(appliance.parts), setting, None, {}
            LOGGER.info("The planned run of %s follows its changed setting", appliance.name)
            changed = True
        return changed

    def replaceable(self, run: PlannedRun, appliance_id: str, now: datetime) -> bool:
        """A run of ``appliance_id`` (or a dryer run planned along with it) that has not started."""
        mine = run.appliance == appliance_id or (run.after == appliance_id and self._along(run.appliance))
        return mine and not _started(run)

    def _along(self, appliance_id: str) -> bool:
        appliance = self.appliances.get(appliance_id)
        return appliance is not None and appliance.kind in DRYERS and bool(appliance.after_washer)

    def _cap_waiting(self, appliance_id: str, now: datetime) -> None:
        """At most ``MAX_WAITING`` runs of one appliance waiting; the oldest go first. A safety net:
        each run is many full plans (OPDRACHT-zephyr-api-plan-snelheid: 9 washes after re-planning)."""
        waiting = [p for p in self.planned if p.appliance == appliance_id and not _started(p)]
        for run in waiting[: max(len(waiting) - MAX_WAITING, 0)]:
            self.planned.remove(run)
            LOGGER.warning("More than %s runs of one appliance planned: the oldest was dropped", MAX_WAITING)

    def new_runs(
        self,
        appliance_id: str,
        runs: int = 1,
        start_after: datetime | None = None,
        done_before: datetime | None = None,
        fixed_start: datetime | None = None,
        minutes: int | None = None,
    ) -> list[PlannedRun]:
        """The runs ``plan`` would announce, not stored (also for a preview). ``minutes``: the run's
        own duration (the chosen program); without it the appliance's duration entity, if any."""
        appliance = self.appliances[appliance_id]
        if minutes is None and appliance.duration_entity:
            minutes = duration_minutes(self.hass.states.get(appliance.duration_entity), dt_util.utcnow())
        length = minutes or len(appliance.profile())
        start, end, at = appliance.start_window(dt_util.now())
        if at is not None and fixed_start is None:
            # *Starten om*: exactly then, also when a caller sends its own window (§2).
            fixed_start, start_after, done_before = at, None, None
        if done_before is not None and start_after is None and appliance.time_mode == "ready" and appliance.time_from:
            # *Niet vóór* also with the caller's own deadline: not before that time on the deadline's
            # day (or the day before, when the deadline comes earlier in the day) (§3).
            start = max(start, not_before_for(dt_util.as_local(done_before), appliance.time_from))
        start = start_after or start
        end = done_before or end
        # Not while the appliance is still busy with a run (§1): its new run waits for the end.
        busy = self.busy_until(appliance_id, dt_util.utcnow())
        if busy is not None and fixed_start is None and start < busy:
            start = busy
            end = max(end, busy + timedelta(minutes=length))
        if fixed_start is not None:
            end = max(end, fixed_start + timedelta(minutes=length))
        after = None
        if appliance.kind in DRYERS:
            washers = [a.id for a in self.appliances.values() if a.kind == WASHER]
            after = next((w for w in washers if any(p.appliance == w for p in self.planned)), None)
        parts = tuple(appliance.parts) if start_after is None and done_before is None else ()
        setting = appliance.setting_key()
        return [
            PlannedRun(appliance_id, start, end, fixed_start, after, parts=parts, setting=setting, minutes=minutes)
            for _ in range(max(runs, 1))
        ]

    def run_view(self, run: PlannedRun) -> dict[str, Any]:
        """A planned run for the contract (OPDRACHT-zephyr-api-appliance-plan §1): its chosen
        start, finish and costs; ``None`` while the planner has not placed it yet."""
        appliance = self.appliances.get(run.appliance)
        start = run.start
        minutes = run.details.get("minutes")
        # The fields of contract v1 stay as they were (``appliance`` is the id there); new ones added.
        view: dict[str, Any] = run.as_dict() | {
            "appliance_id": run.appliance,
            "name": appliance.name if appliance is not None else run.appliance,
            "best_start": None if start is None else start.isoformat(),
            "finish": None if start is None or not minutes else (start + timedelta(minutes=int(minutes))).isoformat(),
        }
        for key in ("cost", "cost_now", "saving", "kwh", "minutes", "solar_share"):
            view[key] = run.details.get(key) if start is not None else None
        if run in self.planned:
            view["index"] = self.planned.index(run)
        return view

    def contract_list(self) -> list[dict[str, Any]]:
        """For ``zephyr.get_appliances``: id, name, kind and the profile the planner uses."""
        out = []
        for a in self.appliances.values():
            profile = a.profile()
            out.append(
                {
                    "appliance_id": a.id,
                    "name": a.name,
                    "kind": a.kind,
                    "plug": a.power_entity is not None,
                    "profile": {"kwh": round(sum(profile) / 60000, 3), "minutes": len(profile), "source": a.profile_source},
                }
            )
        return out

    def plan_response(self) -> dict[str, Any]:
        """For ``zephyr.get_plan`` → ``appliances``."""
        return {"planned": [self.run_view(p) for p in self.planned]}

    def _fire_plan_changed(self) -> None:
        """Event ``zephyr_appliance_plan_changed`` per appliance whose runs moved, changed in cost
        or went away; not for a calculation that left them as they were, nor for a run that the
        planner has not placed yet."""
        for appliance in self.appliances.values():
            runs = self.runs_of(appliance.id)
            if any(r.start is None for r in runs):
                continue
            key = tuple((r.window_start, r.start, round(float(r.details.get("cost") or 0.0), 2)) for r in runs)
            if appliance.id not in self._fired and not key:
                self._fired[appliance.id] = key
                continue
            if self._fired.get(appliance.id) == key:
                continue
            self._fired[appliance.id] = key
            self.hass.bus.async_fire(
                EVENT_APPLIANCE_PLAN_CHANGED,
                {"appliance": appliance.name, "appliance_id": appliance.id, "planned": [self.run_view(r) for r in runs]},
            )

    def _dryers_along(self, washer_id: str, now: datetime) -> list[PlannedRun]:
        """Dryers set to run after the washing: one run each, after the last wash (none if one is planned)."""
        added: list[PlannedRun] = []
        for dryer in self.appliances.values():
            if dryer.kind not in DRYERS or not dryer.after_washer or any(p.appliance == dryer.id for p in self.planned):
                continue
            if dryer.after_washer_id is not None and dryer.after_washer_id != washer_id:
                continue  # it follows another washer
            start, end, at = dryer.start_window(now)
            run = PlannedRun(dryer.id, start, end, at, washer_id, parts=tuple(dryer.parts), setting=dryer.setting_key())
            self.planned.append(run)
            added.append(run)
        return added

    def clear(self, appliance_id: str | None = None) -> int:
        before = len(self.planned)
        along = {
            a.id
            for a in self.appliances.values()
            if appliance_id is not None
            and self.appliances.get(appliance_id) is not None
            and self.appliances[appliance_id].kind == WASHER
            and a.after_washer
        }
        # Clearing the washing also clears the dryer runs that were planned along with it.
        self.planned = [
            p
            for p in self.planned
            if appliance_id is not None and p.appliance != appliance_id and not (p.appliance in along and p.after == appliance_id)
        ]
        self._save()
        self._changed()
        return before - len(self.planned)

    def remove(self, index: int) -> bool:
        """Remove one planned run (its place in ``planned``)."""
        if not 0 <= index < len(self.planned):
            return False
        del self.planned[index]
        self._save()
        self._changed()
        return True

    def profiles(self) -> dict[str, list[float]]:
        return {a.id: a.profile() for a in self.appliances.values()}

    def planning_profiles(self) -> dict[str, list[float]]:
        """The profiles as the planner adds them to the expected use.

        With a plug, the plug's use is left out of the house profile (0.8.54), so a planned run
        counts in full. Without a plug its usual runs are already in the house profile: a planned
        run then counts for ``NO_PLUG_SHARE`` (SPEC-geplande-verbruikers §3.2), so a dishwasher
        on a schedule is not counted twice.
        """
        return {a.id: a.profile() if a.power_entity else [w * NO_PLUG_SHARE for w in a.profile()] for a in self.appliances.values()}

    def excluded_run_energy(self) -> dict[datetime, float]:
        """kWh per quarter of the placed runs of appliances that are also an excluded large
        consumer: in the plan they belong to the load the battery does not feed."""
        profiles = self.planning_profiles()
        out: dict[datetime, float] = {}
        for run in self.planned:
            appliance = self.appliances.get(run.appliance)
            if appliance is None or run.start is None or not self.excluded_double(appliance):
                continue
            for quarter, kwh in quarter_energy(run_profile(run, profiles) if profiles.get(run.appliance) else [], run.start).items():
                out[quarter] = out.get(quarter, 0.0) + kwh
        return out

    def runs_of(self, appliance_id: str) -> list[PlannedRun]:
        return [p for p in self.planned if p.appliance == appliance_id]

    def published(self) -> None:
        """The planner placed the runs (best starts set): update the entities."""
        self._log_choices()
        self.full_use(self.planned)
        self._changed(replan=False)

    def _log_choices(self) -> None:
        """Keep the last ``PLAN_LOG`` choices for the diagnostics: a run placed for the first time or
        moved to another start, with its window and every start judged with its cost. Without it a
        choice that was made the evening before could not be explained the next day."""
        for run in self.planned:
            if run.best_start is None or not run.judged:
                continue
            key = (run.appliance, run.window_start, run.window_end, run.fixed_start, run.best_start)
            if self._logged.get(id(run)) == key:
                continue
            self._logged[id(run)] = key
            appliance = self.appliances.get(run.appliance)
            self.plan_log.append(
                {
                    "at": dt_util.utcnow().isoformat(timespec="seconds"),
                    "appliance": appliance.name if appliance is not None else run.appliance,
                    "window": [run.window_start.isoformat(), run.window_end.isoformat()],
                    "fixed_start": None if run.fixed_start is None else run.fixed_start.isoformat(),
                    "parts": list(run.parts),
                    "after": run.after,
                    "minutes": run.details.get("minutes"),
                    "kwh": run.details.get("kwh"),
                    "choice": run.best_start.isoformat(),
                    "cost": run.details.get("cost"),
                    "cost_now": run.details.get("cost_now"),
                    "cheapest_start": run.details.get("cheapest_start"),
                    "cheapest_cost": run.details.get("cheapest_cost"),
                    "moved_from": run.details.get("moved_from"),
                    "moved_from_cost": run.details.get("moved_from_cost"),
                    "judged": [[t.isoformat(), c] for t, c in run.judged],
                }
            )
            if run.details.get("moved_from"):
                # §3: a move of the best start with both costs, also in the log.
                LOGGER.info(
                    "Best start of %s moved from %s (€ %.3f) to %s (€ %.3f)",
                    appliance.name if appliance is not None else run.appliance,
                    dt_util.as_local(dt_util.parse_datetime(run.details["moved_from"]) or run.best_start).strftime("%H:%M"),
                    run.details.get("moved_from_cost") or 0.0,
                    dt_util.as_local(run.best_start).strftime("%H:%M"),
                    run.details.get("cost") or 0.0,
                )
        live = {id(r) for r in self.planned}
        self._logged = {k: v for k, v in self._logged.items() if k in live}

    def full_use(self, runs: list[PlannedRun]) -> None:
        for run in runs:
            appliance = self.appliances.get(run.appliance)
            if appliance is not None and not appliance.power_entity and "kwh" in run.details:
                # Show the run's full use; the plan counted only part of it on top of the profile.
                run.details["counted_kwh"] = run.details["kwh"]
                run.details["kwh"] = round(run.details["kwh"] / NO_PLUG_SHARE, 3)

    def by_name(self, name: str) -> Appliance | None:
        lowered = name.strip().lower()
        return next((a for a in self.appliances.values() if a.name.lower() == lowered or a.id == name), None)

    def view(self) -> dict[str, Any]:
        """Appliances and planned runs for the panel (SPEC-ui-planner §4.1)."""
        appliances = []
        for a in self.appliances.values():
            profile = a.profile()
            item: dict[str, Any] = {
                "id": a.id,
                "name": a.name,
                "kind": a.kind,
                "plug": a.power_entity is not None,
                "running": a.running,
                # OPDRACHT-apparaat-uitgestelde-start §2: a run planned, a few watts: waiting for its delayed start.
                "waiting": a.waiting_at(dt_util.utcnow(), bool(self.runs_of(a.id))),
                "threshold_w": round(a.threshold, 1),
                "profile": a.profile_source,
                "runs_seen": a.counted_runs,
                "runs_ignored": len(a.runs) - a.counted_runs,
                # §4.2.4: always on and no run in 7 days: part of the base use, not to plan.
                "base_load": a.base_load(dt_util.utcnow()),
                "kwh": round(sum(profile) / 60000, 3),
                "minutes": len(profile),
                "window": {"from": a.window_from or None, "until": a.window_until},
                # The chosen parts of the day, or those the old window from–until covers.
                "parts": a.parts or parts_from_window(a.window_from, a.window_until),
                "after_washer": a.after_washer,
            }
            if a.profile_source == "learned":
                item["profile_w"] = [round(w) for w in profile]
            # OPDRACHT-apparaten-relais-naar-paneel §1: the last runs and the plug's base, as in the diagnostics.
            item["runs"] = [r.summary() for r in a.runs[-RUNS_KEPT:]]
            item["base_w"] = round(a.base_w, 1)
            appliances.append(item)
        planned = []
        for index, p in enumerate(self.planned):
            after = self.appliances.get(p.after) if p.after else None
            planned.append(
                {
                    "index": index,
                    "appliance": p.appliance,
                    "window_start": p.window_start.isoformat(),
                    "window_end": p.window_end.isoformat(),
                    "fixed_start": None if p.fixed_start is None else p.fixed_start.isoformat(),
                    "after": None if after is None else after.name,
                    "best_start": None if p.best_start is None else p.best_start.isoformat(),
                    **p.details,
                }
            )
        return {"revision": self.revision, "appliances": appliances, "planned": planned}

    def diagnostics(self) -> dict[str, Any]:
        return {
            "appliances": [
                {
                    "name": a.name,
                    "kind": a.kind,
                    "plug": a.power_entity is not None,
                    "profile": a.profile_source,
                    "kwh": round(sum(a.profile()) / 60000, 3),
                    "minutes": len(a.profile()),
                    "runs_seen": a.counted_runs,
                    "running": a.running,
                    "waiting": a.waiting_at(dt_util.utcnow(), bool(self.runs_of(a.id))),
                    "threshold_w": round(a.threshold, 1),
                    "base_w": round(a.base_w, 1),
                    "base_load": a.base_load(dt_util.utcnow()),
                    # §4.2.1: the last runs, counted or not and why.
                    "runs": [r.summary() for r in a.runs[-RUNS_KEPT:]],
                }
                for a in self.appliances.values()
            ],
            "planned": [
                {
                    **p.as_dict(),
                    "appliance": self.appliances[p.appliance].name if p.appliance in self.appliances else p.appliance,
                    "best_start": None if p.best_start is None else p.best_start.isoformat(),
                    **p.details,
                }
                for p in self.planned
            ],
            # The last choices, also of runs that are gone (started, done or cancelled).
            "plan_log": list(self.plan_log),
        }


def _watts(value: str) -> float | None:
    if value in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _state_of(state: Any) -> str:
    """A state from ``minimal_response``: a State, or a dict with ``state``."""
    return str(state.get("state")) if isinstance(state, dict) else str(state.state)


def _changed_at(state: Any) -> datetime | None:
    if isinstance(state, dict):
        value = state.get("last_changed")
        if isinstance(value, str):
            return dt_util.parse_datetime(value)
        return value if isinstance(value, datetime) else None
    changed = getattr(state, "last_changed", None)
    return changed if isinstance(changed, datetime) else None


def appliance_entities(hass: HomeAssistant, entry: Any, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """OPDRACHT-zephyr-api-appliance-entities: per appliance of ``contract_list`` its switch,
    power sensor, energy counter and HA device (each or None). A merged appliance (a large consumer
    gone up in it) gives the entities of that consumer where it has none of its own."""
    from .const import CONF_APPLIANCE_MERGED
    from .consumer_store import consumer_items

    consumers = {str(i.get("id")): i for i in consumer_items(entry)}
    registry = er.async_get(hass)

    def device_of(entity: str | None) -> str | None:
        found = registry.async_get(entity) if entity else None
        return found.device_id if found is not None and found.device_id else None

    out = []
    for item in items:
        sub = entry.subentries.get(item["appliance_id"])
        data: Mapping[str, Any] = sub.data if sub is not None else {}
        merged = consumers.get(str(data.get(CONF_APPLIANCE_MERGED) or "")) or {}
        switch = data.get("switch_entity") or merged.get("switch_entity") or None
        power = data.get(CONF_APPLIANCE_POWER) or merged.get("power_entity") or None
        energy = data.get(CONF_APPLIANCE_ENERGY) or merged.get("energy_entity") or None
        out.append(
            {
                **item,
                "switch_entity": switch,
                "power_entity": power,
                "energy_entity": energy,
                "device_id": device_of(power) or device_of(switch),
            }
        )
    return out


DURATION_UNITS: Final = {"s": 1 / 60, "min": 1.0, "h": 60.0, "d": 1440.0}


def duration_minutes(state: Any, now: datetime) -> int | None:
    """OPDRACHT-apparaat-duur: minutes from an appliance's duration entity: a duration sensor (s,
    min, h or d), or a timestamp of when the program would be done (counted from now). None when
    unavailable, unknown, 0 or more than a day: then the profile's own length."""
    if state is None or state.state in ("unavailable", "unknown", ""):
        return None
    attrs = state.attributes
    if attrs.get("device_class") == "timestamp":
        done = dt_util.parse_datetime(state.state)
        value = None if done is None else (dt_util.as_utc(done) - now).total_seconds() / 60
    else:
        try:
            raw = float(state.state)
        except ValueError:
            return None
        factor = DURATION_UNITS.get(str(attrs.get("unit_of_measurement") or ""))
        value = None if factor is None else raw * factor
    if value is None or not 1 <= value <= 24 * 60:
        return None
    return round(value)
