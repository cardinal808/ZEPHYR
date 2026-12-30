"""The off-grid socket of a set (OPDRACHT-offgrid-stopcontact, OPDRACHT-offgrid-paneel-data).

Part of ``ZephyrControl`` (control.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

import time
from functools import partial
from typing import Any, Final

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import (
    async_call_later,
)
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    LOGGER,
)
from .control_base import ControlBase
from .core.zensdk import GRID_OFF_OFF, GRID_OFF_ON, charge_max_command, offgrid_command

ISSUE_LIVE_OFFLINE: Final = "live_without_offline_set"
"""Live started while a set in use was offline: ZEPHYR steers the others (shown once)."""


class OffgridMixin(ControlBase):
    # --- off-grid socket (OPDRACHT-offgrid-stopcontact, OPDRACHT-offgrid-paneel-data) -------

    OFFGRID_CHECK_S: Final = 15.0
    OFFGRID_TRIES: Final = 2
    OFFGRID_MODES: Final = {0: "on", 1: "eco", 2: "off"}

    async def async_set_offgrid(self, key: str, mode: str, source: str = "panel") -> str | None:
        """The user switches the off-grid socket ``on`` or ``off`` (from the panel or the switch,
        ``source``); None when written or already so, else why not: ``shadow`` (ZEPHYR writes
        nothing), ``not_supported`` (offline or no socket), ``flash_limit`` (the set's flash limit is
        reached, OPDRACHT-offgrid-stopcontact-entiteit) or ``not_sent`` (the write failed)."""
        coordinator = self.runtime.coordinators.get(key)
        data = coordinator.data if coordinator is not None else None
        report = data.report if data is not None and data.online else None
        if report is None or report.grid_off_mode is None or key not in self.writers:
            return "not_supported"
        number = coordinator.number if coordinator else None
        if self.shadow:
            self._log_event("offgrid", set=number, mode=mode, written=False, why="shadow", source=source)
            return "shadow"
        # Already so: *eco* (1) counts as on. Writing would cost a flash write, and "on" would turn
        # *eco* into *normal* (HA calls turn_on also for a switch that is on).
        if (mode == "on" and report.grid_off_mode != GRID_OFF_OFF) or (mode == "off" and report.grid_off_mode == GRID_OFF_OFF):
            self._log_event("offgrid", set=number, mode=mode, written=False, why="already", source=source)
            return None
        if not self.engine.flash_ok(key, time.monotonic()):
            self._log_event("offgrid", set=number, mode=mode, written=False, why="flash_limit", source=source)
            return "flash_limit"
        state = self.offgrid.setdefault(key, {"writes": 0})
        state.update(
            {"wanted": GRID_OFF_ON if mode == "on" else GRID_OFF_OFF, "pending": mode, "tries": 0, "failed_at": None, "source": source}
        )
        return None if await self._offgrid_write(key) else "not_sent"

    async def async_set_charge_max(self, key: str, watts: int | None) -> str | None:
        """The user raises (or lowers) the set's own charge limit (``chargeMaxLimit``); ``watts``
        None = the model's maximum. None when written or already so, else why not: ``shadow``,
        ``not_supported`` (offline, or the model's maximum unknown), ``too_high`` (above the
        model's maximum), ``flash_limit`` or ``not_sent``. Probably a flash write: once, alone."""
        coordinator = self.runtime.coordinators.get(key)
        data = coordinator.data if coordinator is not None else None
        report = data.report if data is not None and data.online else None
        limits = coordinator.power_limits() if coordinator is not None else None
        model = (limits or {}).get("charge", {}).get("model")
        if coordinator is None or report is None or key not in self.writers or not model:
            return "not_supported"
        target = int(model if watts is None else watts)
        number = coordinator.number
        if target > model:
            self._log_event("charge_max", set=number, w=target, written=False, why="too_high")
            return "too_high"
        if self.shadow:
            self._log_event("charge_max", set=number, w=target, written=False, why="shadow")
            return "shadow"
        if report.charge_max_limit == target:
            return None
        if not self.engine.flash_ok(key, time.monotonic()):
            self._log_event("charge_max", set=number, w=target, written=False, why="flash_limit")
            return "flash_limit"
        coordinator.own_charge_limit = target
        ok = await self._write_now(key, charge_max_command(target), "charge_max", flash=True)
        self._log_event("charge_max", set=number, w=target, written=ok, was=report.charge_max_limit)
        LOGGER.info(
            "Set %s: charge limit %s → %s W on your request%s", number, report.charge_max_limit, target, "" if ok else ", not written"
        )
        if not ok:
            coordinator.own_charge_limit = None
        return None if ok else "not_sent"

    async def _offgrid_write(self, key: str) -> bool:
        state = self.offgrid[key]
        props = offgrid_command(state["wanted"] == GRID_OFF_ON)
        # In flash, probably: counted as such (B33), and within the flash limit.
        ok = await self._write_now(key, props, "offgrid", flash=True)
        state["tries"] += 1
        state["writes"] += 1
        state["last_write"] = {"at": dt_util.utcnow().isoformat(timespec="seconds"), "value": state["wanted"], "sent": ok}
        self._log_event(
            "offgrid",
            set=self.runtime.coordinators[key].number,
            mode=state["pending"],
            written=ok,
            attempt=state["tries"],
            source=state.get("source", "panel"),
        )
        LOGGER.info(
            "Set %s: off-grid socket %s (%s)%s",
            self.runtime.coordinators[key].number,
            state["pending"],
            state.get("source", "panel"),
            "" if ok else ", not written",
        )
        async_call_later(self.hass, self.OFFGRID_CHECK_S, partial(self._offgrid_check, key))
        return ok

    @callback
    def _offgrid_check(self, key: str, _now: Any) -> None:
        state = self.offgrid.get(key)
        if state is None or state.get("pending") is None:
            return
        data = self.runtime.coordinators[key].data
        report = data.report if data is not None else None
        if report is not None and report.grid_off_mode == state["wanted"]:
            state["pending"] = None
            return
        if state["tries"] < self.OFFGRID_TRIES:
            self.hass.async_create_task(self._offgrid_write(key), "zephyr: off-grid socket again")
            return
        state["pending"] = None
        state["failed_at"] = dt_util.utcnow().isoformat(timespec="seconds")
        state["failed_mode"] = None if report is None else report.grid_off_mode
        self._log_event("offgrid_failed", set=self.runtime.coordinators[key].number, wanted=state["wanted"])

    def offgrid_view(self, key: str) -> dict[str, Any] | None:
        """For zephyr/sets: the socket as the set reports it; None when the set has none."""
        coordinator = self.runtime.coordinators.get(key)
        data = coordinator.data if coordinator is not None else None
        report = data.report if data is not None else None
        if report is None or report.grid_off_mode is None:
            return None
        state = self.offgrid.get(key, {})
        failed_at = state.get("failed_at")
        if failed_at is not None and report.grid_off_mode != state.get("failed_mode"):
            failed_at = state["failed_at"] = None  # the set reported another mode itself (the app)
        return {
            "mode": self.OFFGRID_MODES.get(report.grid_off_mode, str(report.grid_off_mode)),
            "power_w": round(report.offgrid_power) if report.offgrid_power is not None else None,
            "pending": state.get("pending"),
            "failed_at": failed_at,
            "shadow": self.shadow,
        }

    def offgrid_diagnostics(self) -> dict[str, Any]:
        return {
            str(self.runtime.coordinators[key].number): {
                "reported": (self.offgrid_view(key) or {}).get("mode"),
                **{k: v for k, v in state.items() if k in ("writes", "last_write", "failed_at", "pending")},
            }
            for key, state in self.offgrid.items()
            if key in self.runtime.coordinators
        }

    def shortfall_view(self, key: str) -> dict[str, Any] | None:
        watch = self.shortfalls.get(key)
        return None if watch is None else watch.view(time.monotonic())

    def charge_ceiling_view(self, key: str) -> dict[str, Any] | None:
        """OPDRACHT-laadmaximum-per-set-leren: the set's learned charging maximum and its basis."""
        ceiling = self.charge_ceilings.get(key)
        return None if ceiling is None else ceiling.view()

    def live_blockers(self, fresh: bool = False) -> list[str]:
        """Why live cannot start now. ``fresh`` looks in the device registry again (scan #6);
        otherwise the last look is used, as the panel and the switch ask for this often."""
        """Why live control cannot start now (empty: it can)."""
        reasons: list[str] = []
        if not (self.p1_pair or self.p1_entity):
            reasons.append("no P1 sensor chosen")
        elif self.result is None or not self.result.p1_ok:
            reasons.append("P1 is not reporting")
        if not self.runtime.coordinators:
            reasons.append("no sets")
        offline = self.live_offline_sets()
        if offline and len(offline) == sum(1 for c in self.runtime.coordinators.values() if c.own.use):
            # No set to steer: the offline ones block. With another set online they only warn
            # (OPDRACHT-live-geblokkeerd-door-uitgezette-set, decision: live with one warning).
            reasons.extend(f"set {n} is offline" for n in offline)
        for c in self.runtime.coordinators.values():
            if not c.own.use:
                continue  # OPDRACHT-live-geblokkeerd-door-uitgezette-set: switched off by the user
            data = c.data
            if data is None or not data.online or data.report is None:
                continue  # above
            elif data.serial_mismatch:
                reasons.append(f"set {c.number} reports a different serial number")
            elif data.report.fault:
                reasons.append(f"set {c.number} reports an error")
        if self._test_task is not None and not self._test_task.done():
            reasons.append("a write test is running")
        elsewhere = self.runtime.elsewhere
        if elsewhere is not None and fresh:
            elsewhere.check()
        for found in elsewhere.blockers if elsewhere is not None else []:
            reasons.append(f"set {found['set']} is also in {found['integration']}")
        now = time.monotonic()
        for key, at in self.foreign_in_shadow.items():
            coordinator = self.runtime.coordinators.get(key)
            if coordinator is not None and coordinator.own.use and now - at <= self.FOREIGN_BEFORE_LIVE:
                # No seconds in the text: the blockers are a state attribute of the live switch,
                # and a text that changes every step wrote that state at every P1 reading.
                reasons.append(f"set {coordinator.number} is controlled by another system")
        return reasons

    def live_offline_sets(self) -> list[int]:
        """Numbers of the sets in use that are offline now (switched off ones do not count)."""
        out = []
        for c in self.runtime.coordinators.values():
            data = c.data
            if c.own.use and (data is None or not data.online or data.report is None):
                out.append(c.number)
        return sorted(out)

    def live_warnings(self) -> list[str]:
        """What live goes on without: sets in use that are offline while another one runs."""
        offline = self.live_offline_sets()
        if not offline or self.live_blockers():
            return []
        return [f"set {n} is offline" for n in offline]

    @callback
    def watch_live_offline(self) -> None:
        """The warning goes once every set in use is back (it is raised once, when live starts)."""
        if self._live_offline_issue and not self.live_offline_sets():
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_LIVE_OFFLINE)
            self._live_offline_issue = False

    async def async_set_live(self, live: bool, reason: str = "user") -> None:
        if live == (not self.shadow):
            return
        now = time.monotonic()
        if live:
            blockers = self.live_blockers(fresh=True)
            if blockers:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="live_not_possible",
                    translation_placeholders={"reasons": "; ".join(blockers)},
                )
            ir.async_delete_issue(self.hass, DOMAIN, "second_controller")
            ir.async_delete_issue(self.hass, DOMAIN, "leftover_stopped")
            self._foreign.clear()
            self._foreign_seen.clear()
            for writer in self.writers.values():
                writer.last_props = None
                writer.last_at = None
                writer.last_limits = None
                writer.limits_at = None
            self.engine.set_live(True, now, self._views())
            if reason == "resumed":
                self.engine.after_resume(now)
            self.shadow = False
            self.live_since = now
            if self.runtime.elsewhere is not None:
                self.runtime.elsewhere.check()  # issue #457: the warning for a reader, now that ZEPHYR is live
            offline = self.live_offline_sets()
            if offline:
                # Once, when live starts: ZEPHYR steers the other sets.
                LOGGER.warning("Live without set(s) %s: offline; ZEPHYR steers the other sets", offline)
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    ISSUE_LIVE_OFFLINE,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key=ISSUE_LIVE_OFFLINE,
                    translation_placeholders={"sets": ", ".join(str(n) for n in offline)},
                )
                self._live_offline_issue = True
            LOGGER.info("ZEPHYR now controls the sets")
        else:
            self.shadow = True
            self.live_since = None
            self.engine.set_live(False, now, self._views())
            # Once 0 W in RAM, then nothing more: the current system can take over (PLAN-M4b §4).
            await self._all_to_zero()
            LOGGER.info("ZEPHYR back in shadow mode")
        self._log_event("live" if live else "shadow")
        if live:
            # OPDRACHT-herstart-standby §1.2.4: what each set did when live began (by set number).
            self.note_live("live", reason, adopted=self.adopted_view()["adopted"])
        else:
            self.note_live("shadow", reason)
        self.async_step()

    def adopted_view(self) -> dict[str, dict[str, str | None]]:
        """Per set number: the state taken over when live began, and its first command (None: none)."""
        number = {key: str(c.number) for key, c in self.runtime.coordinators.items()}
        engine = self.engine
        return {
            "adopted": {number.get(k, "?"): v for k, v in engine.adopted.items()},
            "first_command": {number.get(k, "?"): engine.first_commands.get(k) for k in engine.adopted},
        }
