"""Planner: diagnostics.

Part of ``PlanRunner`` (planner_runner.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .core.plan_why import room_days
from .core.price_forecast import MODE_USE

if TYPE_CHECKING:
    pass

from .planner_runner_base import PlanRunnerBase


class DiagnosticsMixin(PlanRunnerBase):
    def diagnostics(self) -> dict[str, Any]:
        outcome = self.outcome
        return {
            "settings": {
                "wear_cost": self.settings.wear_cost,
                "grid_charge_cost": self.settings.grid_charge_cost,
                "charge_start_cost": self.settings.charge_start_cost,
                "allow_export": self.settings.allow_export,
                "load_margin": self.settings.load_margin,
                "buffer": self.buffer,
                "buffer_alert": self.buffer_alert,
                "steps": self.settings.steps,
                # OPDRACHT-laden-forceren-alleen-bekende-prijzen §3: what the last run used.
                "force_charge": self.force_charge,
                "calibration_penalty": None if self.used_settings is None else self.used_settings.calibration_penalty,
                "calibration_by": None if self.used_settings is None else self.used_settings.calibration_by,
                "buffer_by": None if self.used_settings is None else self.used_settings.buffer_by,
                # OPDRACHT-plan-wacht-op-verwachte-prijs: per day the margin on forecast prices (all-in €/kWh).
                "forecast_margins": self.forecast_margins,
                # OPDRACHT-marge-runleeftijd-tot-nu: hours since the run as the margin used it (× 1.5 above 24).
                "forecast_run_age_now_h": self.price_forecast.margin_run_age_h if self.forecast_margins else None,
            },
            "inputs": self.inputs,
            # OPDRACHT-ui-prijsverschil-maat: as the panel showed it last.
            "spread": self.spread,
            # OPDRACHT-snelle-opstart §5; without the entities of the inputs (B18).
            # OPDRACHT-profiel-uitschieter §2: hours learned at the bound since the start (live too).
            "profile_outliers": list(self.profile.outliers),
            "profile_fill": {k: v for k, v in self.profile_fill.items() if k != "inputs"}
            | {"running": self._fill_task is not None and not self._fill_task.done()},
            "outcome": None if outcome is None else outcome.summary(),
            "blocks": [] if outcome is None else [b.as_dict() for b in outcome.blocks],
            "why_notes": [] if outcome is None else outcome.why_notes,
            # OPDRACHT-waarom-ruimte-maken: per day the blocks that make room, and the solar forecast behind them.
            "make_room": None
            if outcome is None
            else {"days": room_days(outcome, dt_util.get_default_time_zone()), "solar_source": self.inputs.get("solar_source")},
            "timeline": [] if outcome is None else self._private_timeline(outcome.timeline()),
            "snapshots": list(self.snapshots),
            "profile": self.profile.as_dict(),
            "plan_change": self.plan_change,
            "plan_summaries": [{k: v for k, v in x.items() if k not in ("path", "actions")} for x in self.plan_summaries],
            "profile_check": {
                "too_low": self.profile.too_low,
                "days": self.profile.low_days(),
                "day_steering": round(self.profile.day_steering(dt_util.now().date().isoformat()), 3),
                "steering": round(self.profile.steering(), 3),
            },
            "excluded_profile": None if not self.excluded_entity else self.excluded_profile.as_dict(),
            "rare_profile": None if not self.excluded_entity else self.rare_profile.as_dict(),
            "appliance_plugs": self._plugs(),
            "appliance_search": self._appliance_cache.as_dict(),
            "calibration": self.calibration.view(dt_util.utcnow()),
            "force_charge_since": None if self.force_charge_since is None else self.force_charge_since.isoformat(),
            "vacation_profile": self.vacation_profile.as_dict() if self.vacation_profile.mean_count else None,
            "vacation": None if self.runtime.vacation is None else self.runtime.vacation.diagnostics(),
            "planned_quarters": self.by_quarter,
            "price_forecast": self.price_forecast.diagnostics(self._actual_market),
        }

    def _private_timeline(self, timeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Forecast prices stay private (jeroen.nl terms): no prices on forecast quarters in the diagnostics."""
        ext = self.price_forecast.last
        if ext is None or not ext.used or self.price_forecast.mode != MODE_USE:
            return timeline
        first = ext.used[0].start.isoformat()
        return [{**q, "buy": None, "sell": None} if str(q.get("start", "")) >= first else q for q in timeline]
