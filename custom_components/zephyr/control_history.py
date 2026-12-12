"""Why live started or stopped, and what is kept over restarts.

Part of ``ZephyrControl`` (control.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from homeassistant.const import RESTART_EXIT_CODE
from homeassistant.core import Event
from homeassistant.util import dt as dt_util

from .const import (
    LOGGER,
)
from .control_base import ControlBase
from .control_const import (
    CALIBRATION_KEY,
    CEILING_KEY,
    LAST_LIMITS_KEY,
    P1_QUALITY_KEY,
    SHORTFALL_KEY,
    STOP_ZERO_REASONS,
)
from .core.charge_ceiling import ChargeCeiling
from .core.engine import StepResult
from .core.excluded_load import exclusion_for_controller
from .core.shortfall import ShortfallWatch
from .core.stroom import ZERO_REASONS
from .core.zensdk import power_command


class LiveHistoryMixin(ControlBase):
    # --- why live started or stopped, kept over restarts -----------------------------

    def note_live(self, event: str, reason: str, **details: Any) -> None:
        """Record a switch between live and shadow (or a failed resume) and save it."""
        self.live_history.append({"time": dt_util.utcnow().isoformat(timespec="seconds"), "event": event, "reason": reason, **details})
        self.hass.async_create_task(self._save_live_history(), "zephyr: save the live history")

    @property
    def last_shadow(self) -> dict[str, Any] | None:
        """The last time live control stopped, with the reason."""
        return next((e for e in reversed(self.live_history) if e["event"] == "shadow"), None)

    async def _restore_live_history(self) -> None:
        data = await self._live_store.async_load()
        old = [e for e in (data or {}).get("history", []) if isinstance(e, dict) and "event" in e]
        new = list(self.live_history)
        self.live_history.clear()
        self.live_history.extend(old + new)

    async def _save_live_history(self) -> None:
        await self._live_store.async_save({"history": list(self.live_history)})

    async def _all_to_zero(self) -> None:
        keys = [key for key in self.writers if self._online(key) and not self._busy_itself(key)]
        await asyncio.gather(*(self._write_now(key, power_command(0, include_ac_mode=False), "power") for key in keys))

    def _busy_itself(self, key: str) -> bool:
        """The set calibrates itself or is in bypass: ZEPHYR leaves it alone (SPEC-basis §8)."""
        data = self.runtime.coordinators[key].data
        report = data.report if data else None
        return bool(report and (report.calibrating or report.bypass))

    def _online(self, key: str) -> bool:
        data = self.runtime.coordinators[key].data
        return bool(data and data.online)

    async def _on_stop(self, _event: Event) -> None:
        if not self.shadow:
            # Home Assistant stops (restart or shutdown): the sets keep their last command and
            # ZEPHYR takes over again after the start (B35, B47). 0 W would open the relay and
            # draw from the grid meanwhile; at a power cut there is no time to send it anyway.
            reason = "ha_restart" if self.hass.exit_code == RESTART_EXIT_CODE else "ha_stop"
            code = self.result.reason.code if self.result is not None else None
            if reason == "ha_stop" and code in STOP_ZERO_REASONS:
                # Audit #7: a stop without a restart may last hours. A fixed grid charge or export
                # would run on until full or empty, in dear quarters and past the grid limit: 0 W
                # in RAM. The battery feeds nothing in these states, so the relay costs nothing;
                # delivering to the house (zero on the meter) keeps its command as before.
                LOGGER.warning("Home Assistant stops (no restart) during %s: the sets go to 0 W", code)
                await asyncio.gather(
                    *(self._write_now(key, power_command(0, include_ac_mode=False), "power") for key in self.writers if self._online(key))
                )
            else:
                LOGGER.info("Home Assistant stops: the sets keep their last command")
            self.live_history.append({"time": dt_util.utcnow().isoformat(timespec="seconds"), "event": "restart", "reason": reason})
        await self._save_zero()
        await self._save_aircos()
        await self._save_writes()
        await self._save_peak()
        await self.log_file.async_flush()
        await self._save_live_history()

    def _count_written(self, key: str, kinds: list[str]) -> None:
        now = time.monotonic()
        for kind in kinds:
            self.engine.counters_record(key, kind, now)

    def _count_superseded(self, key: str, kinds: list[str]) -> None:
        self.engine.counters_record(key, "superseded", time.monotonic())

    async def _restore_writes(self) -> None:
        try:
            data = dict(await self._writes_store.async_load() or {})
        finally:
            # Only now may it be written: a save before the read would be what the read returns
            # (HA's Store hands back a pending write) and overwrite the file with a fresh start.
            self._writes_restored = True
        last = data.pop(LAST_LIMITS_KEY, None)
        self._restore_p1_quality(data.pop(P1_QUALITY_KEY, None))
        self._restore_shortfalls(data.pop(SHORTFALL_KEY, None))
        ceilings = data.pop(CEILING_KEY, None)
        if isinstance(ceilings, Mapping):
            for key, item in ceilings.items():
                self.charge_ceilings.setdefault(str(key), ChargeCeiling.restore(item))
        self.set_calibration_watch.restore(data.pop(CALIBRATION_KEY, None))
        if isinstance(last, Mapping):
            self._last_own = {str(k): dict(v) for k, v in last.items() if isinstance(v, Mapping)}
        self.engine.counters_restore(data, time.monotonic(), time.time())

    def _restore_shortfalls(self, stored: Any) -> None:
        """The shortfall periods per set (§2.4 needs three; a restart should not lose them)."""
        if not isinstance(stored, Mapping):
            return
        now, wall = time.monotonic(), time.time()
        for key, items in stored.items():
            watch = ShortfallWatch()
            watch.restore(items, now, wall)
            current = self.shortfalls.get(str(key))
            if current is not None:  # a period began before the store was read: keep it after the old ones
                watch.periods.extend(current.periods)
                watch.period = current.period
            self.shortfalls[str(key)] = watch

    def _restore_p1_quality(self, stored: Any) -> None:
        """The P1 quality counters (``stale_24h``, ``invalid_24h``) over a restart (OPDRACHT-herstart-standby, klein punt)."""
        if not isinstance(stored, Mapping):
            return
        now, wall = time.monotonic(), time.time()
        self.engine.stale_restore([t for t in stored.get("stale") or [] if isinstance(t, int | float)], now, wall)
        self.engine.probes_restore(stored.get("probes") or [], now, wall)
        for item in stored.get("gaps") or []:
            if isinstance(item, list | tuple) and len(item) == 2:
                at = now - (wall - float(item[0]))
                if now - at <= 86400:
                    self.p1_gaps.append((at, float(item[1])))

    async def _save_writes(self, _now: datetime | None = None) -> None:
        if not self._writes_restored:
            return
        last = {key: dict(w.last_limits) for key, w in self.writers.items() if w.last_limits is not None}
        # Scan #17: the last own limits per set, so after a restart only ZEPHYR's own command is stopped.
        now, wall = time.monotonic(), time.time()
        p1 = {
            "stale": self.engine.stale_export(now, wall),
            "probes": self.engine.probes_export(now, wall),
            "gaps": [[round(wall - (now - at), 1), length] for at, length in self.p1_gaps if now - at <= 86400],
        }
        shortfall = {key: w.export(now, wall) for key, w in self.shortfalls.items() if w.periods or w.period is not None}
        data = {
            **self.engine.counters_export(now, wall),
            LAST_LIMITS_KEY: {**self._last_own, **last},
            P1_QUALITY_KEY: p1,
            SHORTFALL_KEY: shortfall,
            CEILING_KEY: {key: c.export() for key, c in self.charge_ceilings.items()},
            CALIBRATION_KEY: self.set_calibration_watch.export(),
        }
        await self._writes_store.async_save(data)

    async def _restore_zero(self) -> None:
        """Once per start (issue #597): the stored day merged into what the first steps collected.
        Not after a hand-over: the score came along in memory."""
        if self._zero_restored:
            return
        self._zero_restored = True
        data = await self._zero_store.async_load()
        self.zero.restore(data, dt_util.now().date())

    async def _save_zero(self, _now: datetime | None = None) -> None:
        if self.zero.day is not None:
            await self._zero_store.async_save(self.zero.as_dict())

    def _zero_step(self, now: float, result: StepResult, excluded: float) -> None:
        """Feed the zero score: steering only when live and regulating the meter (core/stroom.py)."""
        local = dt_util.now()
        steering = not self.shadow and result.reason.code.value in ZERO_REASONS and result.grid_power is not None
        grid = result.grid_power
        target = 0.0 if grid is None else exclusion_for_controller(excluded, grid, result.battery_power or 0.0)
        deviation = None if grid is None else grid - target
        self.regulation.add(now, grid, target, result.setpoint, result.battery_power, steering)
        seconds = local.hour * 3600 + local.minute * 60 + local.second + local.microsecond / 1e6
        self.zero.add(now, local.date(), seconds, steering, deviation)
