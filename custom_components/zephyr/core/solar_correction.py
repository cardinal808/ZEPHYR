"""ZEPHYR's correction of the solar forecast (option *Correct the solar forecast*).

The weather itself ZEPHYR cannot forecast better than the source; what it can learn are the errors
that come back every day at the same hours: shade, an orientation other than the one given, dirty
panels, an inverter that clips. Three parts, from what Home Assistant and ZEPHYR already hold:

* **ceiling**: per week of the year and hour of the day, the most the installation ever produced
  (Home Assistant's long-term statistics of the solar counters, ±2 weeks around it). A forecast
  above it is cut to it.
* **level per month**: real production / forecast over the days of that month, from the daily
  forecast in the statistics (when the forecast sensor is kept there), shrunk towards 1 with few days.
* **shape per hour**: real / forecast per hour of the day over the recent days ZEPHYR stored the
  day-ahead forecast for, divided by the overall ratio of those days, so it moves energy between
  hours and leaves the level to the month.

Every factor is limited to ``FACTOR_RANGE``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any, Final

from .solar_history import ForecastPeriod

FACTOR_RANGE: Final = (0.6, 1.4)
SHRINK_DAYS: Final = 10
"""Days at which a month's or hour's own ratio weighs as much as no correction."""
CEILING_WEEKS: Final = 2
"""Weeks on either side whose production counts for the ceiling of a week."""
CEILING_MIN_DAYS: Final = 10
"""Days of production needed within those weeks before an hour gets a ceiling."""
CEILING_MARGIN: Final = 1.05
MIN_DAY_KWH: Final = 0.2
"""Days below this (forecast or real) say nothing about the ratio (snow, an outage)."""
MIN_HOUR_KWH: Final = 0.05


def _clamp(value: float) -> float:
    return min(max(value, FACTOR_RANGE[0]), FACTOR_RANGE[1])


def _shrunk(ratio: float, days: int) -> float:
    return _clamp(1.0 + (ratio - 1.0) * days / (days + SHRINK_DAYS))


def _week(day: date) -> int:
    return day.isocalendar()[1]


def build_ceiling(hourly: Mapping[datetime, float]) -> dict[tuple[int, int], float]:
    """Per (ISO week, local hour) the most produced in an hour within ±``CEILING_WEEKS`` weeks, for
    hours with at least ``CEILING_MIN_DAYS`` days of data. ``hourly``: local hour start → kWh."""
    best: dict[tuple[int, int], float] = {}
    count: dict[tuple[int, int], int] = {}
    for start, kwh in hourly.items():
        key = (_week(start.date()), start.hour)
        best[key] = max(best.get(key, 0.0), max(kwh, 0.0))
        count[key] = count.get(key, 0) + 1
    out: dict[tuple[int, int], float] = {}
    for week in range(1, 54):
        for hour in range(24):
            near = [((week - 1 + d) % 53 + 1, hour) for d in range(-CEILING_WEEKS, CEILING_WEEKS + 1)]
            days = sum(count.get(k, 0) for k in near)
            if days >= CEILING_MIN_DAYS:
                out[(week, hour)] = max(best.get(k, 0.0) for k in near)
    return out


def month_levels(forecast_days: Mapping[date, float], real_days: Mapping[date, float]) -> dict[int, tuple[float, int]]:
    """Per month (factor, days) from the daily forecast against the real production."""
    sums: dict[int, list[float]] = {}
    for day, forecast in forecast_days.items():
        real = real_days.get(day)
        if real is None or forecast < MIN_DAY_KWH or real < MIN_DAY_KWH:
            continue
        item = sums.setdefault(day.month, [0.0, 0.0, 0.0])
        item[0] += real
        item[1] += forecast
        item[2] += 1
    return {m: (_shrunk(s[0] / s[1], int(s[2])), int(s[2])) for m, s in sums.items() if s[1] > 0}


@dataclass(frozen=True, slots=True)
class DayPairs:
    """One day of the stored day-ahead forecast next to the production, per local hour (kWh)."""

    day: date
    forecast: Mapping[int, float]
    real: Mapping[int, float]


def hour_shape(days: Sequence[DayPairs]) -> tuple[dict[int, tuple[float, int]], float | None]:
    """Per hour (factor, days) relative to the overall ratio of these days, and that overall ratio
    (shrunk), the level when no month level is known."""
    total_real = total_forecast = 0.0
    used = 0
    per_hour: dict[int, list[float]] = {}
    for pair in days:
        f_day, r_day = sum(pair.forecast.values()), sum(pair.real.values())
        if f_day < MIN_DAY_KWH or r_day < MIN_DAY_KWH:
            continue
        used += 1
        total_real += r_day
        total_forecast += f_day
        for hour, forecast in pair.forecast.items():
            if forecast < MIN_HOUR_KWH:
                continue
            item = per_hour.setdefault(hour, [0.0, 0.0, 0.0])
            item[0] += pair.real.get(hour, 0.0)
            item[1] += forecast
            item[2] += 1
    if not used or total_forecast <= 0:
        return {}, None
    overall = total_real / total_forecast
    shape = {h: (_shrunk(s[0] / s[1] / overall, int(s[2])), int(s[2])) for h, s in per_hour.items() if s[1] > 0}
    return shape, _shrunk(overall, used)


@dataclass(slots=True)
class SolarModel:
    ceiling: dict[tuple[int, int], float] = field(default_factory=dict)
    months: dict[int, tuple[float, int]] = field(default_factory=dict)
    hours: dict[int, tuple[float, int]] = field(default_factory=dict)
    recent_level: float | None = None
    built: str | None = None

    @property
    def ready(self) -> bool:
        return bool(self.ceiling or self.months or self.hours or self.recent_level is not None)

    def factor(self, local: datetime) -> float:
        level = self.months.get(local.month, (None, 0))[0]
        if level is None:
            level = self.recent_level if self.recent_level is not None else 1.0
        shape = self.hours.get(local.hour, (1.0, 0))[0]
        return _clamp(level * shape)

    def cap_kw(self, local: datetime) -> float | None:
        top = self.ceiling.get((_week(local.date()), local.hour))
        return None if top is None else top * CEILING_MARGIN

    def correct(self, periods: Iterable[ForecastPeriod], to_local: Callable[[datetime], datetime]) -> list[ForecastPeriod]:
        """The periods corrected (kW): × level × shape, then cut to the ceiling; the band the same."""
        out: list[ForecastPeriod] = []
        for period in periods:
            local = to_local(datetime.fromisoformat(period.start))
            factor = self.factor(local)
            cap = self.cap_kw(local)

            def fix(value: float | None, factor: float = factor, cap: float | None = cap) -> float | None:
                if value is None:
                    return None
                v = max(value, 0.0) * factor
                return min(v, cap) if cap is not None else v

            estimate = fix(period.estimate)
            out.append(
                replace(
                    period,
                    estimate=estimate if estimate is not None else 0.0,
                    estimate10=fix(period.estimate10),
                    estimate90=fix(period.estimate90),
                )
            )
        return out

    def summary(self) -> dict[str, Any]:
        return {
            "built": self.built,
            "ceiling_hours": len(self.ceiling),
            "months": {str(m): {"factor": round(f, 3), "days": n} for m, (f, n) in sorted(self.months.items())},
            "hours": {str(h): {"factor": round(f, 3), "days": n} for h, (f, n) in sorted(self.hours.items())},
            "recent_level": None if self.recent_level is None else round(self.recent_level, 3),
        }


def build_model(
    hourly: Mapping[datetime, float],
    forecast_days: Mapping[date, float],
    pairs: Sequence[DayPairs],
    built: str | None = None,
) -> SolarModel:
    """The model from the production per hour, the daily forecast and the recent day pairs."""
    real_days: dict[date, float] = {}
    for start, kwh in hourly.items():
        real_days[start.date()] = real_days.get(start.date(), 0.0) + max(kwh, 0.0)
    for pair in pairs:  # ZEPHYR's own record counts too (days the statistics may lack)
        real_days.setdefault(pair.day, sum(pair.real.values()))
    hours, recent = hour_shape(pairs)
    return SolarModel(build_ceiling(hourly), month_levels(forecast_days, real_days), hours, recent, built)


def quality(
    pairs: Sequence[DayPairs],
    model_for: Callable[[DayPairs], SolarModel],
    to_local: Callable[[date, int], datetime],
) -> dict[str, Any]:
    """Raw against corrected, per day (kWh): mean absolute error and bias over ``pairs``.
    ``model_for(day)`` gives the model without that day (so the correction is not graded on itself)."""
    raw_err: list[float] = []
    fixed_err: list[float] = []
    for pair in pairs:
        real = sum(pair.real.values())
        raw = sum(pair.forecast.values())
        if raw < MIN_DAY_KWH and real < MIN_DAY_KWH:
            continue
        model = model_for(pair)
        corrected = 0.0
        for hour, kwh in pair.forecast.items():
            local = to_local(pair.day, hour)
            v = max(kwh, 0.0) * model.factor(local)
            cap = model.cap_kw(local)
            corrected += min(v, cap) if cap is not None else v
        raw_err.append(raw - real)
        fixed_err.append(corrected - real)

    def stats(errors: list[float]) -> dict[str, float | int | None]:
        if not errors:
            return {"days": 0, "mean_error_kwh": None, "bias_kwh": None}
        return {
            "days": len(errors),
            "mean_error_kwh": round(sum(abs(e) for e in errors) / len(errors), 3),
            "bias_kwh": round(sum(errors) / len(errors), 3),
        }

    return {"raw": stats(raw_err), "corrected": stats(fixed_err)}
