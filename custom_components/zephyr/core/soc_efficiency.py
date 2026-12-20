"""What the SOC really does: a correction of the planner's efficiency per direction.

OPDRACHT-planner-rendement-celverlies-en-buiten-banden (14-12). The learned efficiency
(``energy_counters.effective_eta``) is AC ↔ DC as the set reports it. Losses in the cells, or a
SOC that rises less than the DC energy says, fall outside it. The day balance of the cost log
shows them, once the set's own constant use is taken off (that the planner has apart as
``drain_kw``; counting it here too would count it twice).

Seen (3 sets, 0.8.558): a day of only charging 2.9 % less into the battery than η_in says, a day
of only delivering 4.4 % more out of it than η_out says; together ±84 % round trip against the
89.7 % the planner used.

Per direction, over days that go (nearly) one way:

- charging: ≥ ``MIN_KWH`` charged and ≥ ``ONE_WAY`` of the energy moved; the factor f on η_in
  that makes ``charged × η_in × f − delivered ÷ η_out − own use`` equal the SOC change;
- delivering: the same with the factor on η_out.

A day whose difference is within ``RESOLUTION_STEPS`` SOC steps counts as 1.0 (no evidence
either way, and not left out: that would only keep the days that show a loss). The median of
at least ``MIN_DAYS`` such days, bounded to ``BOUNDS``; fewer days: no correction.

The etas given must be the learned ones, not already corrected: the correction is relative to
them. Pure Python.
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping
from typing import Any, Final

MIN_KWH: Final = 1.0
ONE_WAY: Final = 0.8
MIN_DAYS: Final = 3
DAYS: Final = 7
"""The last this many qualifying days per direction count."""
BOUNDS: Final = (0.85, 1.0)
RESOLUTION_STEPS: Final = 2
"""A difference within this many 1 % SOC steps of the whole battery is no evidence."""
MIN_QUARTERS: Final = 92
PLAUSIBLE_DAY: Final = (0.5, 1.5)
"""A day's factor outside this is a counting error (a gap, a restart), not the battery: listed, not
counted (OPDRACHT-planner-rendement-splitsing §5: a day with −0.42)."""


def _day_factor(day: Mapping[str, Any], eta_in: float, eta_out: float, capacity_kwh: float) -> tuple[str, float] | None:
    """(direction, factor) of one day of the balance, or None when it does not go one way."""
    charged = float(day.get("charged_kwh") or 0.0)
    delivered = float(day.get("delivered_kwh") or 0.0)
    measured = day.get("soc_change_kwh")
    own = float(day.get("self_use_kwh") or 0.0)
    moved = charged + delivered
    if measured is None or int(day.get("quarters") or 0) < MIN_QUARTERS or moved <= 0:
        return None
    measured = float(measured)
    expected = charged * eta_in - delivered / eta_out - own
    noise = RESOLUTION_STEPS * capacity_kwh / 100
    if charged >= MIN_KWH and charged / moved >= ONE_WAY:
        if abs(expected - measured) <= noise:
            return "in", 1.0
        # charged × η_in × f − delivered ÷ η_out − own = measured
        return "in", (measured + delivered / eta_out + own) / (charged * eta_in)
    if delivered >= MIN_KWH and delivered / moved >= ONE_WAY:
        if abs(expected - measured) <= noise:
            return "out", 1.0
        # delivered ÷ (η_out × f) = charged × η_in − own − measured
        taken = charged * eta_in - own - measured
        if taken <= 0:
            return None
        return "out", delivered / (eta_out * taken)
    return None


def soc_correction(
    balance: Iterable[Mapping[str, Any]], eta_in: float, eta_out: float, capacity_kwh: float | None, first_day: str | None = None
) -> dict[str, Any]:
    """The factors on η_in and η_out (1.0 without enough days), with the days they come from.
    ``balance``: ``cost_checks.energy_balance`` with the own use taken off; ``first_day``: the
    first day with data (incomplete, left out)."""
    out: dict[str, Any] = {"in": 1.0, "out": 1.0, "days_in": 0, "days_out": 0, "days": []}
    if not capacity_kwh:
        return out
    per: dict[str, list[float]] = {"in": [], "out": []}
    for day in balance:
        if first_day is not None and day.get("day") == first_day:
            continue
        found = _day_factor(day, eta_in, eta_out, capacity_kwh)
        if found is None:
            continue
        direction, factor = found
        entry = {"day": day.get("day"), "direction": direction, "factor": round(factor, 4)}
        if PLAUSIBLE_DAY[0] <= factor <= PLAUSIBLE_DAY[1]:
            per[direction].append(factor)
        else:
            entry["ignored"] = True
        out["days"].append(entry)
    for direction, factors in per.items():
        recent = factors[-DAYS:]
        out[f"days_{direction}"] = len(recent)
        if len(recent) >= MIN_DAYS:
            out[direction] = round(min(BOUNDS[1], max(BOUNDS[0], statistics.median(recent))), 4)
    return out
