"""Payback time of the battery (experimental, OPDRACHT-terugverdientijd-accu-experimenteel).

Two ways to know what the battery saves in a year:

* **measured** (from ``MEASURED_DAYS`` days of the cost log on): the battery's savings per day as on
  *Besparing*; when net metering ends within the coming year, those days priced without it
  (``rate_by_day``), since the battery saves more once export no longer nets against import.
  With a full year measured, the last 365 days; before that, the days measured spread over the
  year with a seasonal shape (``season_weights``).
* **export** (before that): what the battery could have stored of last year's export, a day at a
  time (at most its usable capacity a day), times its efficiency and what a stored kWh is worth
  (import price minus what exporting it pays).

``years`` is the total time from the start to the moment the purchase is earned back:
the time already passed plus (purchase − saved so far) / savings per year.
"""

from __future__ import annotations

import calendar
from collections.abc import Callable, Mapping
from datetime import date, timedelta
from typing import Any, Final

MEASURED_DAYS: Final = 60
"""Days of measured savings before the prognosis rests on them instead of on last year's export."""
SEASON_FLOOR: Final = 0.5
"""Part of a day's savings that does not follow the season (price trade works all year)."""


def season_weights(export_by_day: Mapping[date, float] | None, usable_kwh: float) -> dict[int, float]:
    """Per month a weight (mean 1) for how much the battery saves then: half flat (trade), half
    following what it could store of the export. Flat without export figures."""
    flat = dict.fromkeys(range(1, 13), 1.0)
    if not export_by_day or usable_kwh <= 0:
        return flat
    sums: dict[int, list[float]] = {}
    for day, kwh in export_by_day.items():
        item = sums.setdefault(day.month, [0.0, 0.0])
        item[0] += min(max(kwh, 0.0), usable_kwh)
        item[1] += 1
    per_day = {m: s[0] / s[1] for m, s in sums.items() if s[1]}
    if not per_day or sum(per_day.values()) <= 0:
        return flat
    mean = sum(per_day.values()) / len(per_day)
    return {m: SEASON_FLOOR + (1 - SEASON_FLOOR) * per_day.get(m, mean) / mean for m in range(1, 13)}


def _days_in(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def _add_months(day: date, months: float) -> date:
    whole = int(months)
    year, month = divmod(day.month - 1 + whole, 12)
    first = date(day.year + year, month + 1, 1)
    return first + timedelta(days=round((months - whole) * 30.4))


def payback(
    purchase_eur: float,
    since: date,
    today: date,
    saved_by_day: Mapping[date, float],
    export_by_day: Mapping[date, float] | None,
    usable_kwh: float,
    efficiency: float,
    value_per_kwh: Callable[[int], float],
    rate_by_day: Mapping[date, float] | None = None,
) -> dict[str, Any]:
    """The payback figures (the ``payback`` of ``zephyr/savings``). ``value_per_kwh(month)``: € per
    kWh taken from the battery instead of the grid, for that month of the coming year.
    ``rate_by_day``: the same days' savings as the coming year will price them (without net
    metering); the prognosis rests on these, what is saved so far stays ``saved_by_day``."""
    measured = {d: v for d, v in saved_by_day.items() if since <= d <= today}
    saved_total = sum(measured.values())
    rate = measured if rate_by_day is None else {d: rate_by_day.get(d, v) for d, v in measured.items()}
    weights = season_weights(export_by_day, usable_kwh)
    per_year: float | None = None
    per_month: dict[int, float] = {}
    forecast: dict[str, Any] | None = None
    if len(measured) >= MEASURED_DAYS:
        basis = "measured"
        if len(measured) >= 365:
            last = {d: v for d, v in rate.items() if d > today - timedelta(days=365)}
            per_year = sum(last.values())
            for d, v in last.items():
                per_month[d.month] = per_month.get(d.month, 0.0) + v
        else:
            base = sum(rate.values()) / sum(weights[d.month] for d in measured) if measured else 0.0
            per_month = {m: base * weights[m] * _days_in(today.year, m) for m in range(1, 13)}
            per_year = sum(per_month.values())
    else:
        basis = "export"
        if export_by_day and usable_kwh > 0:
            stored: dict[int, float] = {}
            counted: dict[int, int] = {}
            for day, kwh in export_by_day.items():
                stored[day.month] = stored.get(day.month, 0.0) + min(max(kwh, 0.0), usable_kwh)
                counted[day.month] = counted.get(day.month, 0) + 1
            for m in range(1, 13):
                if counted.get(m):
                    kwh_month = stored[m] / counted[m] * _days_in(today.year, m)
                    per_month[m] = kwh_month * efficiency * value_per_kwh(m)
            if per_month:
                per_year = sum(per_month.values()) * 12 / len(per_month)
            forecast = {
                "kwh": round(usable_kwh, 2),
                "efficiency": round(efficiency, 3),
                "export_kwh_year": round(sum(max(v, 0.0) for v in export_by_day.values()) * 365 / max(len(export_by_day), 1)),
            }
    years: float | None = None
    ready_month: str | None = None
    if per_year is not None and per_year > 0:
        left_years = max(purchase_eur - saved_total, 0.0) / per_year
        passed = max((today - since).days, 0) / 365.25
        years = round(passed + left_years, 1)
        ready_month = _add_months(date(today.year, today.month, 1), left_years * 12).strftime("%Y-%m")
    # Per month from the month of ``since`` up to and including December of next year: the past
    # measured, the current and coming months expected (the same month's expectation every year, so a
    # whole coming year adds up to ``per_year_eur``). ``eur`` null where there is nothing.
    months: list[dict[str, Any]] = []
    year, month = since.year, since.month
    while (year, month) <= (today.year + 1, 12):
        start = date(year, month, 1)
        end = date(year, month, _days_in(year, month))
        key = f"{year:04d}-{month:02d}"
        if (year, month) < (today.year, today.month):
            eur = sum(v for d, v in measured.items() if start <= d <= end)
            months.append({"month": key, "eur": round(eur, 2) if any(start <= d <= end for d in measured) else None, "expected": False})
        else:
            expected = per_month.get(month)
            months.append({"month": key, "eur": None if expected is None else round(expected, 2), "expected": True})
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    out: dict[str, Any] = {
        "purchase_eur": round(purchase_eur, 2),
        "saved_total_eur": round(saved_total, 2),
        "since": since.isoformat(),
        "per_year_eur": None if per_year is None else round(per_year, 2),
        "years": years,
        "ready_month": ready_month,
        "basis": basis,
        # The prognosis without net metering: the measured days priced as the coming year will be.
        "no_net_metering": rate_by_day is not None and basis == "measured",
        "days_measured": len(measured),
        "months": months,
    }
    if forecast is not None:
        out["forecast"] = forecast
    return out
