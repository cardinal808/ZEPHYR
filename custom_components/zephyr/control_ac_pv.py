"""The way out for a Mix's AC-coupled solar in the control (OPDRACHT-mix-pv-in-ac-poort d, b).

Part of ``ZephyrControl``; the rules are in ``core.ac_pv_outlet``. Only with the trial option
``ac_pv_outlet`` on, only for a set that reports an open PV-IN AC port, only live.
"""

from __future__ import annotations

from typing import Any

from .const import CONF_AC_PV_OUTLET
from .control_base import ControlBase
from .core.ac_pv_outlet import OutletState, adjust

TICK_S = 10.0


class AcPvMixin(ControlBase):
    def _ac_pv_eligible(self, key: str) -> Any:
        """The report of a set with an open AC port, or None (also with the option off)."""
        if not self.entry.options.get(CONF_AC_PV_OUTLET) or not self.ac_pv_inverter(key):
            return None  # §2 (mix-4000): only a set with an inverter on that port
        c = self.runtime.coordinators.get(key)
        report = c.data.report if c is not None and c.data is not None and c.data.online else None
        return report if report is not None and report.ac_pv_switch == 1 else None

    def _ac_pv_adjust(self, key: str, props: dict[str, int], now: float) -> dict[str, int]:
        """The command to write for this set: the engine's, or the outlet's instead."""
        report = self._ac_pv_eligible(key)
        if report is None or "inputLimit" not in props or "outputLimit" not in props:
            return props
        self._ac_pv_intent[key] = dict(props)
        state = self._ac_pv_outlets.setdefault(key, OutletState())
        ceil = min(x for x in (self.engine.settings.max_soc, report.max_soc, 100.0) if x is not None)
        floor = max(x for x in (self.engine.settings.min_soc, report.min_soc, 0.0) if x is not None)
        curtail = self.runtime.curtail
        changed = adjust(
            props,
            state=state,
            now=now,
            ac_mode=int(report.ac_mode) if report.ac_mode is not None else None,
            soc=report.soc,
            ceil_soc=ceil,
            floor_soc=floor,
            sun_expected_kw=self._ac_pv_sun_kw(),
            curtail_now=bool(curtail is not None and curtail.export_blocked),
        )
        for event in state.events:
            self._log_event(event.pop("event"), set=self.runtime.coordinators[key].number, **event)
        state.events.clear()
        return props if changed is None else changed

    def _ac_pv_tick(self, now: float) -> None:
        """Every ``TICK_S``: the AC solar per set, and the outlet opened, closed after a back-off or
        reopened, also when the engine sends nothing new."""
        if now - self._ac_pv_ticked < TICK_S:
            return
        self._ac_pv_ticked = now
        for key, intent in list(self._ac_pv_intent.items()):
            report = self._ac_pv_eligible(key)
            writer = self.writers.get(key)
            if report is None or writer is None:
                continue
            self._ac_pv_outlets.setdefault(key, OutletState()).observe(now, report.ac_pv_power)
            props = self._ac_pv_adjust(key, intent, now)
            last = writer.last_limits or {}
            if (props.get("inputLimit"), props.get("outputLimit")) != (last.get("inputLimit"), last.get("outputLimit")):
                writer.send(props, [])

    def _ac_pv_sun_kw(self) -> float:
        """kW of solar the plan expects in this or the next quarter (the lift starts ahead)."""
        from datetime import timedelta

        from homeassistant.util import dt as dt_util

        planner = self.runtime.planner
        outcome = planner.outcome if planner is not None else None
        if outcome is None or not outcome.slots:
            return self._solar_expected_kw()
        now = dt_util.utcnow()
        quarter = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
        wanted = (quarter, quarter + timedelta(minutes=15))
        return max((s.solar_kwh * 4 for s in outcome.slots if s.start in wanted), default=0.0)

    def ac_pv_outlet_view(self, key: str, now: float) -> dict[str, Any] | None:
        state = self._ac_pv_outlets.get(key)
        return None if state is None else state.view(now)
