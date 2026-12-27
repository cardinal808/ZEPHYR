"""The rest of today's solar forecast set by what is already produced (27-12, option *Adjust the
solar forecast during the day*).

The correction (``solar_correction``) learns once a day from the past; the source is read every
half hour. A day that is clearly sunnier or duller than forecast stays so for hours, so: the
production since the first counter reading of today against the forecast for that time gives a
factor for the rest of today. Damped while little has been forecast yet (one cloud does not set
the afternoon), within ``FACTOR_RANGE``; tomorrow starts at 1 again.

Pure Python.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, Final

from .solar_history import ForecastPeriod

FACTOR_RANGE: Final = (0.5, 1.5)
MIN_EXPECTED_KWH: Final = 0.3
"""Below this much forecast so far the factor stays 1 (morning, winter)."""
FULL_WEIGHT_KWH: Final = 2.0
"""From this much forecast so far the measured ratio counts in full; before, part of the way."""
STEP_H: Final = 0.5
"""The usual length of a forecast period (h); a period lasts until the next, at most this."""


def expected_kwh(periods: Sequence[ForecastPeriod], start: datetime, end: datetime) -> float:
    """kWh the periods forecast between ``start`` and ``end`` (aware datetimes)."""
    items = sorted((datetime.fromisoformat(p.start), max(p.estimate, 0.0)) for p in periods)
    total = 0.0
    for i, (at, kw) in enumerate(items):
        until = items[i + 1][0] if i + 1 < len(items) else at + timedelta(hours=STEP_H)
        until = min(until, at + timedelta(hours=STEP_H))
        lo, hi = max(at, start), min(until, end)
        if hi > lo:
            total += kw * (hi - lo).total_seconds() / 3600
    return total


def today_factor(periods: Sequence[ForecastPeriod], since: datetime, now: datetime, produced_kwh: float) -> dict[str, Any]:
    """The factor for the rest of today: ``{"factor", "produced_kwh", "expected_kwh", "weight"}``."""
    expected = expected_kwh(periods, since, now)
    if expected < MIN_EXPECTED_KWH or produced_kwh < 0:
        return {"factor": 1.0, "produced_kwh": round(max(produced_kwh, 0.0), 2), "expected_kwh": round(expected, 2), "weight": 0.0}
    weight = min(1.0, expected / FULL_WEIGHT_KWH)
    ratio = produced_kwh / expected
    factor = min(max(1.0 + weight * (ratio - 1.0), FACTOR_RANGE[0]), FACTOR_RANGE[1])
    return {
        "factor": round(factor, 3),
        "produced_kwh": round(produced_kwh, 2),
        "expected_kwh": round(expected, 2),
        "weight": round(weight, 2),
    }


def adjust_today(
    periods: Sequence[ForecastPeriod], factor: float, now: datetime, local: Callable[[datetime], datetime]
) -> list[ForecastPeriod]:
    """The periods of the rest of today (from the one going on) times ``factor``; others as they are."""
    if factor == 1.0:
        return list(periods)
    today = local(now).date()
    out: list[ForecastPeriod] = []
    for p in periods:
        at = datetime.fromisoformat(p.start)
        if local(at).date() == today and at + timedelta(hours=STEP_H) > now:
            out.append(
                replace(
                    p,
                    estimate=p.estimate * factor,
                    estimate10=None if p.estimate10 is None else p.estimate10 * factor,
                    estimate90=None if p.estimate90 is None else p.estimate90 * factor,
                )
            )
        else:
            out.append(p)
    return out
