"""The price difference of a day as the panel shows it above the plan chart (OPDRACHT-ui-prijsverschil-maat).

Before: the dearest quarter against the day's mean, as a percentage of the all-in price. For grid
charging what counts is cheap → dear, in cents: the mean of the ``n`` dearest minus the ``n``
cheapest quarters of the day, ``n`` the quarters the battery needs to charge its usable energy.
With beside it the difference from which grid charging pays, as the planner weighs it.

Pure Python.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, Final

MIN_N: Final = 4


def day_spread(
    quarters: Sequence[tuple[float, float | None]],
    usable_kwh: float,
    charge_kw: float,
    eta: float,
    wear_cost: float,
    grid_charge_cost: float,
) -> dict[str, Any] | None:
    """``quarters``: (all-in buy, bare market or None) of every quarter of one day. None without
    quarters or without a battery that can charge."""
    if len(quarters) < 2 * MIN_N or charge_kw <= 0 or usable_kwh <= 0 or eta <= 0:
        return None
    n = max(MIN_N, math.ceil(usable_kwh / charge_kw * 4))
    n = min(n, len(quarters) // 2)
    ordered = sorted(quarters, key=lambda q: q[0])
    low, high = ordered[:n], ordered[-n:]
    low_avg = sum(q[0] for q in low) / n
    high_avg = sum(q[0] for q in high) / n
    diff = high_avg - low_avg
    # As the planner weighs it: what is lost charging at the cheap price, the wear and the cost of
    # grid charging.
    break_even = low_avg / eta - low_avg + wear_cost + grid_charge_cost
    market_pct = None
    if all(q[1] is not None for q in low + high):
        low_m = sum(float(q[1]) for q in low if q[1] is not None) / n
        high_m = sum(float(q[1]) for q in high if q[1] is not None) / n
        if low_m > 0:
            market_pct = round((high_m - low_m) / low_m * 100)
    return {
        "n": n,
        "kwh": round(usable_kwh, 1),
        "low_avg": round(low_avg, 4),
        "high_avg": round(high_avg, 4),
        "diff": round(diff, 4),
        "break_even": round(break_even, 4),
        "pays": diff > break_even,
        "market_pct": market_pct,
    }
