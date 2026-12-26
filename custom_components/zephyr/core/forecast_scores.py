"""Forecast scores per source, per day (VOORSTEL-plan-tegen-werkelijkheid-planner D).

Whether a bad day lay with the forecast or with the decision starts with how good each forecast
was. Per local day: the mean absolute error of each price forecast (bare market price, €/kWh) for
1 and 2 days ahead, of the solar forecast (kWh per hour) and of the use (the day-ahead plan's
absolute error, kWh per quarter). From what ZEPHYR keeps anyway: the price forecast runs (120
days), the stored solar forecasts and the cost log's day totals. Error figures only: no forecast
values leave ZEPHYR (jeroen.nl's data stays private).

Pure Python.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta, tzinfo
from typing import Any, Final

DAYS: Final = 90
AHEAD: Final = (1, 2)
"""Days ahead scored: the run made the day before (1) and two days before (2)."""
MIN_QUARTERS: Final = 48
"""A source's day counts from this many quarters with a real price (half a day)."""


def price_day(
    runs: Mapping[str, Sequence[Mapping[str, Any]]],
    actual: Callable[[datetime], float | None],
    day: date,
    tz: tzinfo,
) -> dict[str, dict[str, Any]]:
    """Per source and day ahead: ``{"mae": €/kWh, "bias": €/kWh, "quarters": n}`` for local ``day``.

    A run is the source's forecast kept on its run day (``day`` field, local ISO date) with
    ``slots`` of ``[start ISO, market]``; for ``ahead`` the run of ``day − ahead``."""
    out: dict[str, dict[str, Any]] = {}
    for name, items in runs.items():
        per: dict[str, Any] = {}
        for ahead in AHEAD:
            run_day = (day - timedelta(days=ahead)).isoformat()
            run = next((r for r in items if r.get("day") == run_day), None)
            if run is None:
                continue
            errors: list[float] = []
            for slot in run.get("slots") or []:
                start = datetime.fromisoformat(str(slot[0]))
                if start.astimezone(tz).date() != day:
                    continue
                real = actual(start)
                if real is not None:
                    errors.append(float(slot[1]) - real)
            if len(errors) >= MIN_QUARTERS:
                per[str(ahead)] = {
                    "mae": round(sum(abs(e) for e in errors) / len(errors), 4),
                    "bias": round(sum(errors) / len(errors), 4),
                    "quarters": len(errors),
                }
        if per:
            out[name] = per
    return out


def solar_day(forecast: Mapping[int, float], real: Mapping[int, float]) -> dict[str, Any] | None:
    """The solar forecast of one day against production, per local hour (kWh)."""
    hours = sorted(set(forecast) | set(real))
    if not hours:
        return None
    errors = [float(forecast.get(h, 0.0)) - float(real.get(h, 0.0)) for h in hours]
    return {
        "mae_kwh_h": round(sum(abs(e) for e in errors) / len(errors), 3),
        "forecast_kwh": round(sum(float(v) for v in forecast.values()), 2),
        "real_kwh": round(sum(float(v) for v in real.values()), 2),
    }


def load_day(total: Mapping[str, Any]) -> dict[str, Any] | None:
    """The use against the day-ahead plan of one day total: absolute error per quarter (kWh)."""
    quarters = int(total.get("ahead_quarters") or 0)
    if quarters <= 0 or "ahead_load_abs_err" not in total:
        return None
    return {
        "mae_kwh_q": round(float(total["ahead_load_abs_err"]) / quarters, 3),
        "expected_kwh": round(float(total.get("ahead_load_kwh") or 0.0), 2),
        "real_kwh": round(float(total.get("ahead_actual_load_kwh") or 0.0), 2),
        "quarters": quarters,
    }


def summary(days: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Means over the days given: per price source and day ahead, solar and use."""
    price: dict[str, dict[str, list[float]]] = {}
    solar: list[float] = []
    load: list[float] = []
    for d in days:
        for name, per in (d.get("price") or {}).items():
            for ahead, item in per.items():
                price.setdefault(name, {}).setdefault(ahead, []).append(float(item["mae"]))
        if d.get("solar"):
            solar.append(float(d["solar"]["mae_kwh_h"]))
        if d.get("load"):
            load.append(float(d["load"]["mae_kwh_q"]))

    def mean(values: list[float], digits: int) -> dict[str, Any] | None:
        return {"mean": round(sum(values) / len(values), digits), "days": len(values)} if values else None

    return {
        "price": {name: {ahead: mean(v, 4) for ahead, v in per.items()} for name, per in sorted(price.items())},
        "solar": mean(solar, 3),
        "load": mean(load, 3),
    }
