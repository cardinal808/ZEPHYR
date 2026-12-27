"""Hindsight: how well the day could have gone (VOORSTEL-plan-tegen-werkelijkheid-planner C).

The day is planned again with everything that was measured: the real use, solar and prices,
the same battery and settings, from the same state of charge. The difference between the
measured costs and these optimal costs is what the day lost to forecasts and decisions
(*regret*). Next to the split of the plan check (``plan_check.CAUSES``): when that split is small
but the regret large, the plan's decisions were the cause, not the forecasts.

The battery's content at the end differs between the two; the optimal costs are corrected for it
at the plan's own end value (the day's cheapest buy price × the delivering efficiency).

Pure Python.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from .planner import Battery, PlannerSettings, Slot, plan

QUARTER_H: Final = 0.25
MIN_QUARTERS: Final = 92
"""A day counts with this many complete quarters (a DST day has 92 or 100)."""


def hindsight(
    records: Sequence[Mapping[str, Any]],
    battery: Battery,
    settings: PlannerSettings,
    min_soc: float,
    capacity_kwh: float,
) -> dict[str, Any] | None:
    """The day's measured and optimal costs and the regret (€), or None when the day is not complete.

    ``records``: the cost log's quarters of one local day, in order, each with ``buy``, ``sell``,
    ``house_kwh``, ``excluded_kwh``, ``solar_kwh``, ``soc`` (% at the end) and ``cost``.
    ``capacity_kwh``: the nominal capacity the SOC refers to; ``min_soc``: the floor of ``battery``."""
    usable = [r for r in records if all(r.get(k) is not None for k in ("buy", "sell", "house_kwh", "solar_kwh", "soc", "cost"))]
    if len(usable) < MIN_QUARTERS or len(usable) != len(records) or capacity_kwh <= 0:
        return None
    slots = []
    excluded_cost = 0.0
    for r in usable:
        excluded = float(r.get("excluded_kwh") or 0.0)
        slots.append(
            Slot(
                hours=QUARTER_H,
                buy=float(r["buy"]),
                sell=float(r["sell"]),
                load_kwh=max(float(r["house_kwh"]) - excluded, 0.0),
                solar_kwh=max(float(r["solar_kwh"]), 0.0),
                other_import_kwh=excluded,
            )
        )
        excluded_cost += excluded * float(r["buy"])

    def energy(soc: float) -> float:
        return min(max((soc - min_soc) / 100 * capacity_kwh, 0.0), battery.capacity_kwh)

    # The SOC at the start of the day: the first quarter's end, near enough (one quarter of use).
    start = energy(float(usable[0]["soc"]))
    end_actual = energy(float(usable[-1]["soc"]))
    best = plan(slots, battery, start, settings)
    if not best.steps:
        return None
    end_optimal = best.steps[-1].energy_after
    end_price = max(min(s.buy for s in slots), 0.0) * battery.eta_out
    optimal = best.cost + excluded_cost - (end_optimal - end_actual) * end_price
    actual = sum(float(r["cost"]) for r in usable)
    return {
        "actual": round(actual, 3),
        "optimal": round(optimal, 3),
        "regret": round(actual - optimal, 3),
        "end_kwh": {"actual": round(end_actual, 2), "optimal": round(end_optimal, 2)},
        "quarters": len(usable),
    }
