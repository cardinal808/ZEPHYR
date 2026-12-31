"""After a restart in shadow mode: a command that keeps running is stopped (SPEC-planner §7).

Part of ``ZephyrControl`` (control.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

import time

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    LOGGER,
)
from .control_base import ControlBase
from .control_const import (
    LEFTOVER_AFTER_S,
    LEFTOVER_WATCH_S,
)
from .core.engine import Mode
from .core.zensdk import power_command


class LeftoverMixin(ControlBase):
    # --- after a restart: a command that keeps running (SPEC-planner §7) ----------------

    def watch_leftover(self, reason: str) -> None:
        """After a restart ZEPHYR was live but now waits in shadow mode (``live_off_after_restart``,
        or live control not resumed yet). The sets keep their last command meanwhile (B50: no
        0 W at the stop). Still charging or delivering after a minute → 0 W once, with a melding:
        the live-off that the restart skipped. Not when someone else writes in between."""
        self._leftover = {"reason": reason, "since": time.monotonic(), "seen": {}, "stopped": {}}

    def _check_leftover(self, now: float) -> None:
        watch = self._leftover
        assert watch is not None
        if not self.shadow or now - watch["since"] > LEFTOVER_WATCH_S:
            self._leftover = None  # live again (the engine has it), or long past the restart
            return
        for key in self.writers:
            data = self.runtime.coordinators[key].data
            report = data.report if data and data.online else None
            if report is None or key in watch["stopped"] or self._busy_itself(key):
                continue
            running = report.smart_mode == 1 and (report.input_limit > 0 or report.output_limit > 0)
            limits = (report.input_limit, report.output_limit, report.ac_mode)
            first = watch["seen"].setdefault(key, limits)
            own = self.writers[key].last_limits or self._last_own.get(key)  # handed over, or from the store
            mine = own is not None and (own.get("inputLimit"), own.get("outputLimit")) == (report.input_limit, report.output_limit)
            if not running or first != limits or not mine:
                # Idle, another system writes, or not the last command of ZEPHYR itself (scan #17:
                # a fixed value another system holds is not ZEPHYR's leftover): leave it.
                watch["stopped"][key] = None
                continue
            if now - watch["since"] < LEFTOVER_AFTER_S:
                continue
            watch["stopped"][key] = {"input_limit": report.input_limit, "output_limit": report.output_limit}
            self.hass.async_create_task(self._stop_leftover(key, report.input_limit, report.output_limit, watch["reason"]))

    async def _stop_leftover(self, key: str, charge: int, deliver: int, reason: str) -> None:
        number = self.runtime.coordinators[key].number  # B18: the set's number in the log, not its serial
        if not await self._write_now(key, power_command(0, include_ac_mode=False), "power"):
            # Audit: the set did not take the 0 W (offline just after a restart, say). Not
            # stopped: try again at the next check, and no notice that says it stopped.
            watch = self._leftover
            if watch is not None:
                watch["stopped"].pop(key, None)
            LOGGER.warning("After the restart set %s still runs its last command in shadow mode; stopping it failed, trying again", number)
            return
        what = f"charging {charge} W" if charge > 0 else f"delivering {deliver} W"
        LOGGER.warning("After the restart set %s still ran its last command (%s) in shadow mode: 0 W", number, what)
        self._log_event("leftover_stopped", set=key, charge=charge, deliver=deliver, reason=reason)
        self.leftover_stopped.append(
            {"time": dt_util.utcnow().isoformat(timespec="seconds"), "set": key, "charge": charge, "deliver": deliver, "reason": reason}
        )
        del self.leftover_stopped[:-10]
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            "leftover_stopped",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="leftover_stopped",
            translation_placeholders={"power": str(charge or deliver)},
        )

    @property
    def previous_mode(self) -> Mode:
        """The mode a fast mode returns to."""
        return self._previous_mode

    @callback
    def async_set_mode(self, mode: Mode, since: str | None = None) -> None:
        """A new mode. ``since``: when it was chosen, on a restore (the moment kept over the restart),
        else now when it differs from the current mode."""
        if mode in (Mode.FAST_CHARGE, Mode.FAST_DISCHARGE) and self.engine.mode not in (Mode.FAST_CHARGE, Mode.FAST_DISCHARGE):
            self._previous_mode = self.engine.mode
        changed = mode is not self.engine.mode
        if since is not None:
            self.mode_since = since
        elif changed:
            self.mode_since = dt_util.utcnow().isoformat()
        self.engine.set_mode(mode, time.monotonic())
        self._apply_poll_interval()
        if changed and self.runtime.planner is not None:
            self.runtime.planner.async_request("settings")  # §5: recalculate on a mode change
        self.async_step()
