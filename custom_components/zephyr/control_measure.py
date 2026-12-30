"""Writes outside the engine: the write test (PLAN-M4b §2.8), the measurement of the own use (V16) and the guarded direct write (audit #2).

Part of ``ZephyrControl`` (control.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Mapping
from typing import Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    LOGGER,
)
from .control_base import ControlBase
from .control_const import (
    _measured_nothing,
)
from .core.engine import Mode
from .core.self_use import (
    DEFAULT_MINUTES,
    MAX_MINUTES,
    MIN_MINUTES,
    OFFLINE_STOP_S,
    PHASES,
    SOLAR_STOP_W,
    Measurement,
    phase_watts,
    snapshot,
)
from .core.test_summary import summarize
from .core.zensdk import power_command, standby_command

_sleep = asyncio.sleep
"""The own-use measurement waits through this (a test replaces it to move the clock)."""


class MeasureMixin(ControlBase):
    # --- write test (PLAN-M4b §2.8) ---------------------------------------------

    async def async_test_command(self, power: int, duration: float) -> None:
        if not self.shadow:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="test_live")
        if self.engine.mode is not Mode.STANDBY:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="test_not_standby")
        if self.small_power.running is not None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="small_power_busy")
        if self._test_task is not None and not self._test_task.done():
            self._test_task.cancel()
            await asyncio.wait([self._test_task])
        self._test_task = self.hass.async_create_background_task(self._run_test(int(power), float(duration)), "zephyr write test")

    async def _run_test(self, power: int, duration: float) -> None:
        self.test = {
            "power": power,
            "duration": duration,
            "started": dt_util.utcnow().isoformat(timespec="seconds"),
            "p1_before": None if self.result is None or self.result.grid_power is None else round(self.result.grid_power),
            "reports": [],
        }
        self._test_started = time.monotonic()
        self._test_seen = {}
        try:
            if power != 0:
                for key in self.writers:
                    data = self.runtime.coordinators[key].data
                    if not self._online(key) or data is None or data.report is None:
                        continue
                    r = data.report
                    await self._write_now(
                        key,
                        power_command(power, include_ac_mode=True, charge_max=r.charge_max_limit, deliver_max=r.inverse_max_power),
                        "power",
                    )
                self._log_event("test", power=power)
                steps = max(1, math.ceil(duration / 2))
                for _ in range(steps):  # counted, not clocked: robust against clock jumps
                    await asyncio.sleep(duration / steps)
                    self._record_test_reports()
        except asyncio.CancelledError:
            pass
        finally:
            for key in self.writers:
                if self._online(key):
                    await self._write_now(key, standby_command(), "test", flash=True)
            self._log_event("test_end")
            if self.test is not None:
                self.test["finished"] = dt_util.utcnow().isoformat(timespec="seconds")
                if power != 0:
                    self.tests.append({"started": self.test["started"], "duration": duration, **summarize(self.test)})
            self.async_step()

    # --- measurement of the own use (V16) ----------------------------------------------

    def self_use_blocked(self) -> str | None:
        """Why the measurement cannot start now: ``live``, ``mode``, ``busy``, ``no_sets``; None = it can."""
        if not self.shadow:
            return "live"
        if self.engine.mode is not Mode.STANDBY:
            return "mode"
        if (
            (self._test_task is not None and not self._test_task.done())
            or self.self_use is not None
            or self.small_power.running is not None
        ):
            return "busy"
        if not any(self._online(key) for key in self.writers):
            return "no_sets"
        return None

    def self_use_view(self) -> dict[str, Any]:
        running = self.self_use
        now = time.monotonic()
        return {
            "shadow": self.shadow,
            "blocked": self.self_use_blocked(),
            "running": None
            if running is None
            else {
                "phase": running.phase,
                "minutes": running.minutes,
                "started": running.started,
                "phase_left_s": max(0, round(running.minutes * 60 - (now - running.phase_start))),
            },
            "last": self.self_use_last,
            # OPDRACHT-herstart-standby §3.2.2: the estimate from the energy balance, and what the
            # planner and the balance use (``source``: measured, estimated or none).
            **self._self_use_estimate(),
        }

    def _self_use_estimate(self) -> dict[str, Any]:
        costs = self.runtime.costs
        if costs is None:
            return {"estimated_w": None, "estimate_days": [], "used_w": 0.0, "source": "none"}
        used, source = costs.self_use_w()
        return {
            "estimated_w": costs.self_use.get("estimated_w"),
            "estimate_days": costs.self_use.get("days", []),
            "estimate_reason": costs.self_use.get("reason"),
            "method": costs.self_use.get("method", "none"),
            "anchors_w": costs.self_use.get("anchors_w"),
            "days_w": costs.self_use.get("days_w"),
            "periods": costs.self_use.get("periods", []),
            "used_w": used,
            "source": source,
        }

    async def async_self_use_start(self, minutes: int = DEFAULT_MINUTES) -> str | None:
        """Start the measurement (two phases of ``minutes``); returns why not, or None."""
        blocked = self.self_use_blocked()
        if blocked is not None:
            return blocked
        minutes = min(max(int(minutes), MIN_MINUTES), MAX_MINUTES)
        self.self_use = Measurement(minutes, dt_util.utcnow().isoformat(timespec="seconds"))
        self._self_use_task = self.hass.async_create_background_task(self._run_self_use(), "zephyr own-use measurement")
        self._log_event("self_use_start", minutes=minutes)
        return None

    async def async_self_use_stop(self) -> None:
        if self.self_use is not None:
            self.self_use.stopped = self.self_use.stopped or "user"
        if self._self_use_task is not None and not self._self_use_task.done():
            self._self_use_task.cancel()
            await asyncio.wait([self._self_use_task])

    def _self_use_snapshots(self, now: float) -> dict[str, Any]:
        energy = self.runtime.energy
        out = {}
        for key, coordinator in self.runtime.coordinators.items():
            counter = energy.counters.sets.get(coordinator.serial) if energy is not None else None
            if counter is not None:
                out[key] = snapshot(now, counter.kwh, counter.pack_kwh)
        return out

    def _self_use_stop_reason(self, offline_since: dict[str, float], now: float) -> str | None:
        if not self.shadow:
            return "live"
        if self.engine.mode is not Mode.STANDBY:
            return "mode"
        for key, coordinator in self.runtime.coordinators.items():
            data = coordinator.data
            if not coordinator.own.use:
                continue  # switched off by the user: it does not stop the measurement
            if data is None or not data.online or data.report is None:
                offline_since.setdefault(key, now)
                if now - offline_since[key] > OFFLINE_STOP_S:
                    return "offline"
                continue
            offline_since.pop(key, None)
            if (data.report.solar_power or 0.0) > SOLAR_STOP_W:
                return "solar"
        return None

    async def _run_self_use(self) -> None:
        measurement = self.self_use
        assert measurement is not None
        offline_since: dict[str, float] = {}
        try:
            for phase in PHASES:
                measurement.phase = phase
                for key in self.writers:
                    if self._online(key):
                        if phase == "standby":
                            await self._write_now(key, standby_command(), "standby", flash=True)
                        else:
                            await self._write_now(key, power_command(0, include_ac_mode=False), "power")
                await _sleep(30)  # let the set settle in the new state before counting
                measurement.phase_start = time.monotonic()
                measurement.starts = self._self_use_snapshots(measurement.phase_start)
                end = measurement.phase_start + measurement.minutes * 60
                last_refresh = time.monotonic()
                while time.monotonic() < end:
                    await _sleep(min(10.0, max(end - time.monotonic(), 0.0)))
                    reason = self._self_use_stop_reason(offline_since, time.monotonic())
                    if reason is not None:
                        measurement.stopped = reason
                        return
                    if phase == "awake" and time.monotonic() - last_refresh >= 50:
                        # Keep it awake: the same 0 W in RAM now and then.
                        for key in self.writers:
                            if self._online(key):
                                await self._write_now(key, power_command(0, include_ac_mode=False), "power")
                        last_refresh = time.monotonic()
                ends = self._self_use_snapshots(time.monotonic())
                for key, start in measurement.starts.items():
                    if key in ends:
                        measurement.results.setdefault(key, {})[phase] = phase_watts(start, ends[key])
            measurement.finished = dt_util.utcnow().isoformat(timespec="seconds")
        except asyncio.CancelledError:
            measurement.stopped = measurement.stopped or "restart"
        finally:
            for key in self.writers:
                if self._online(key):
                    await self._write_now(key, standby_command(), "standby", flash=True)
            summary = measurement.summary()
            if summary["complete"] or self.self_use_last is None:
                self.self_use_last = summary
                try:
                    await self._self_use_store.async_save(summary)
                except Exception:
                    LOGGER.debug("Own-use measurement not saved", exc_info=True)
            elif not summary["complete"]:
                self.self_use_last = {**self.self_use_last, "last_attempt": {"started": summary["started"], "stopped": summary["stopped"]}}
            self._log_event("self_use_end", stopped=summary["stopped"])
            self.self_use = None
            self.async_step()

    async def _restore_self_use(self) -> None:
        data = await self._self_use_store.async_load()
        if isinstance(data, dict) and self.self_use_last is None:
            if data.get("complete") and all(_measured_nothing(s) for s in (data.get("sets") or {}).values()):
                # Stored before 0.8.223: a measurement of only zeros counted as complete (§3.2.1).
                data = {**data, "complete": False, "reason": "no_data"}
            self.self_use_last = data

    def _record_test_reports(self) -> None:
        if self.test is None:
            return
        t = round(time.monotonic() - self._test_started, 1)
        p1 = None if self.result is None or self.result.grid_power is None else round(self.result.grid_power)
        for key, c in self.runtime.coordinators.items():
            r = c.data.report if c.data else None
            if r is None:
                continue
            if r.timestamp is not None and self._test_seen.get(key) == r.timestamp:
                continue  # the same report again: no new sample
            self._test_seen[key] = r.timestamp
            self.test["reports"].append(
                {
                    "t": t,
                    "set": c.number,
                    "ts": r.timestamp,
                    "battery": round(r.battery_power_ac),
                    # OPDRACHT-offgrid-niet-als-laden: what the P1 sees, and the off-grid socket.
                    "ac_exchange": round(r.ac_exchange),
                    "offgrid_power": round(r.offgrid_power),
                    "home": round(r.output_home_power),
                    "grid_in": round(r.grid_input_power),
                    "dc": round(sum(p.power for p in r.packs)),
                    "soc": r.soc,
                    "p1": p1,
                    "smartMode": r.smart_mode,
                    "acMode": None if r.ac_mode is None else int(r.ac_mode),
                    "inputLimit": r.input_limit,
                    "outputLimit": r.output_limit,
                }
            )
        del self.test["reports"][:-200]

    def log_max_limit(self, number: int, details: dict[str, list[int | None]], own: bool = False) -> None:
        """A set's maximum changed by another system (OPDRACHT-setgrenzen-melding §1), or by ZEPHYR
        on the user's request (``own``): a log line."""
        self._log_event("max_limit_own" if own else "max_limit", set=number, **details)

    def log_packs(self, number: int, details: dict[str, list[Any]]) -> None:
        """A pack added to or removed from a set: a log line with the count and the capacity."""
        self._log_event("packs", set=number, **details)

    async def _write_now(self, key: str, props: Mapping[str, int], kind: str, *, flash: bool = False) -> bool:
        """Write now, outside the engine (measurements, the test, off-grid, leaving live; audit #2).

        A flash write past the flash limit is not sent: a standby becomes 0 W in RAM (the
        engine's safety net), another flash write is refused. A write counts once the set
        accepted it; a failure or a refusal is logged and goes to the decision log (audit #15).
        """
        writer = self.writers.get(key)
        if writer is None:
            return False
        number = self.runtime.coordinators[key].number
        if flash and not self.engine.flash_ok(key, time.monotonic()):
            if props.get("smartMode") == 0 and "inputLimit" in props and "outputLimit" in props:
                props, kind = power_command(0, include_ac_mode=False), "power"
                LOGGER.warning("Set %s: flash limit reached, 0 W in RAM instead of standby", number)
                self._log_event("flash_limit", set=number, kind="standby", sent="ram_zero")
            else:
                LOGGER.warning("Set %s: flash limit reached, %s not written", number, kind)
                self._log_event("flash_limit", set=number, kind=kind, sent=None)
                return False
        try:
            ok = await writer.send_now(props)
        except Exception as err:  # a direct write must never break a measurement's clean-up
            LOGGER.warning("Set %s: %s write failed: %s", number, kind, err)
            ok = False
        if ok:
            self.engine.counters_record(key, kind, time.monotonic())
        else:
            self._log_event("write_failed", set=number, kind=kind)
        return ok

    def _log_event(self, event: str, **extra: Any) -> None:
        self.log_file.add({"time": dt_util.utcnow().isoformat(timespec="seconds"), "event": event, **extra})
