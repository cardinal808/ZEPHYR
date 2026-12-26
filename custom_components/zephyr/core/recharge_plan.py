"""How far to recharge below the minimum, from the plan (OPDRACHT-bijladen-tot-minimum-pendelt §5.2).

Below the minimum the engine recharges a set (standby use of its own). Without the plan it goes to
``RECHARGE_HYSTERESIS`` above the minimum; a small battery with a large standby use then starts
again within an hour or two. With the plan it recharges, in one round, what the sets use in standby
until the plan next gains energy (a planned charge or solar), and it does not start a separate round
when that gain is close.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Final

from .engine import RECHARGE_DEEP, RECHARGE_HYSTERESIS, RECHARGE_MAX, RechargeHint

GAIN_KWH: Final = 0.02
"""kWh a quarter that counts as the plan gaining energy (more than a rounding of the standby use)."""
WAIT_HOURS: Final = 2.0
"""A gain within this many hours: no separate recharge (as long as the standby use until then stays
well above ``RECHARGE_DEEP`` below the minimum)."""
WAIT_MARGIN: Final = 1.0
"""%-points of ``RECHARGE_DEEP`` the standby use until the gain may take while waiting."""
QUARTER: Final = timedelta(minutes=15)
CHEAPER_EUR: Final = 0.01
"""€/kWh a quarter must be cheaper than now to wait for it (IDEE-ondergrens A); with a fixed price
nothing is cheaper, so nothing changes."""


def recharge_hint(
    moment: datetime,
    starts: Sequence[datetime],
    energy_before: Sequence[float],
    energy_after: Sequence[float],
    drain_kw: float,
    capacity_kwh: float,
    buy: Sequence[float] | None = None,
) -> RechargeHint | None:
    """The hint for ``moment``; None without a plan for that quarter or without a capacity.

    ``starts``/``energy_before``/``energy_after``: per quarter of the plan, its start and the energy
    in the battery before and after it (kWh). ``drain_kw``: the sets' standby use from the battery.
    ``buy``: the import price per quarter; with it the hint names the cheaper quarters before the
    next gain (``RechargeHint.cheaper_in``).
    """
    if capacity_kwh <= 0 or not starts or moment >= starts[-1] + QUARTER:
        return None
    gain: datetime | None = None
    seen = False
    now_price: float | None = None
    ahead: list[tuple[datetime, float]] = []
    prices = list(buy) if buy is not None and len(buy) >= len(starts) else None
    for i, (start, before, after) in enumerate(zip(starts, energy_before, energy_after, strict=False)):
        if start + QUARTER <= moment:
            continue
        seen = True
        if after > before + GAIN_KWH:
            gain = max(start, moment)
            break
        if prices is not None:
            if now_price is None:
                now_price = prices[i]
            else:
                ahead.append((start, prices[i]))
    if not seen:
        return None
    drain_pct_h = round(max(drain_kw, 0.0) / capacity_kwh * 100, 3)
    cheaper = tuple(
        round((start - moment).total_seconds() / 3600, 2)
        for start, price in ahead
        if now_price is not None and price <= now_price - CHEAPER_EUR
    )
    if gain is None:
        # No gain in the plan (26-12: solar exported, no charge before the end of the horizon). With
        # prices: only what the standby use takes until the cheapest quarter ahead, where a further
        # round costs least; before, it bought ``RECHARGE_MAX`` at once, at a dear moment too. Now
        # the cheapest, or without prices: the most in one round.
        if now_price is None or not ahead or min(price for _, price in ahead) >= now_price:
            return RechargeHint(RECHARGE_MAX, cheaper_in=cheaper, drain_pct_h=drain_pct_h)
        cheapest = min(ahead, key=lambda item: (item[1], item[0]))[0]
        hours = (cheapest - moment).total_seconds() / 3600
        use = max(drain_kw, 0.0) * hours / capacity_kwh * 100
        return RechargeHint(round(min(max(use + 1.0, RECHARGE_HYSTERESIS), RECHARGE_MAX), 1), cheaper_in=cheaper, drain_pct_h=drain_pct_h)
    hours = (gain - moment).total_seconds() / 3600
    use = max(drain_kw, 0.0) * hours / capacity_kwh * 100
    target = min(max(use + 1.0, RECHARGE_HYSTERESIS), RECHARGE_MAX)
    wait = hours <= WAIT_HOURS and use <= RECHARGE_DEEP - WAIT_MARGIN
    return RechargeHint(round(target, 1), wait, cheaper, drain_pct_h)
