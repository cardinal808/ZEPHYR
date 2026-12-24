"""ZEPHYR's correction of the solar forecast."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from zephyr_core.solar_correction import (
    DayPairs,
    SolarModel,
    build_ceiling,
    build_model,
    hour_shape,
    month_levels,
    quality,
)
from zephyr_core.solar_history import ForecastPeriod


def _sunny_hours(day: date, peak: float, shade_hour: int | None = None) -> dict[datetime, float]:
    """Production per local hour: a bell from 8 to 17, optionally shaded in one hour."""
    out = {}
    for hour in range(8, 18):
        kwh = peak * max(0.0, 1 - abs(hour - 12.5) / 5)
        if hour == shade_hour:
            kwh *= 0.3
        out[datetime(day.year, day.month, day.day, hour)] = kwh
    return out


def test_the_ceiling_is_the_most_produced_per_week_and_hour() -> None:
    hourly: dict[datetime, float] = {}
    start = date(2025, 6, 1)
    for i in range(30):
        hourly.update(_sunny_hours(start + timedelta(days=i), 3.0 if i % 3 == 0 else 1.5, shade_hour=15))
    ceiling = build_ceiling(hourly)
    week = date(2025, 6, 15).isocalendar()[1]
    assert ceiling[(week, 12)] == pytest.approx(3.0 * 0.9)
    assert ceiling[(week, 15)] == pytest.approx(3.0 * 0.5 * 0.3)  # the shade every afternoon
    assert (date(2025, 12, 15).isocalendar()[1], 12) not in ceiling  # no data that time of year


def test_the_level_per_month_shrinks_with_few_days() -> None:
    forecast = {date(2025, 1, d): 5.0 for d in range(1, 31)} | {date(2025, 7, 1): 20.0}
    real = {date(2025, 1, d): 4.0 for d in range(1, 31)} | {date(2025, 7, 1): 10.0}
    levels = month_levels(forecast, real)
    assert levels[1] == (pytest.approx(1 + (0.8 - 1) * 30 / 40), 30)
    assert levels[7][0] == pytest.approx(1 + (0.5 - 1) * 1 / 11)  # one day: little change
    assert 6 not in levels


def test_the_shape_moves_energy_between_hours_not_the_level() -> None:
    """The forecast is right over the day but too high at 15:00 (shade) and too low at noon."""
    pairs = [DayPairs(date(2026, 12, 1) + timedelta(days=i), {12: 1.0, 15: 1.0}, {12: 1.3, 15: 0.7}) for i in range(20)]
    shape, level = hour_shape(pairs)
    assert level == pytest.approx(1.0)
    assert shape[12][0] == pytest.approx(1 + 0.3 * 20 / 30) and shape[15][0] == pytest.approx(1 - 0.3 * 20 / 30)


def test_the_correction_cuts_to_the_ceiling_and_scales_the_band() -> None:
    model = SolarModel(ceiling={(date(2026, 6, 15).isocalendar()[1], 12): 2.0}, months={6: (0.8, 30)})
    local = datetime(2026, 6, 15, 12, 0)
    periods = [
        ForecastPeriod(local.replace(tzinfo=UTC).isoformat(), 4.0, 3.0, 5.0),
        ForecastPeriod(local.replace(hour=9, tzinfo=UTC).isoformat(), 1.0, None, None),
    ]
    fixed = model.correct(periods, lambda t: t.replace(tzinfo=None))
    assert fixed[0].estimate == pytest.approx(2.1) and fixed[0].estimate10 == pytest.approx(2.1)  # 3.2 → cut to 2.0 × 1.05
    assert fixed[1].estimate == pytest.approx(0.8) and fixed[1].estimate10 is None  # no ceiling at 9: only the level
    assert SolarModel().correct(periods, lambda t: t.replace(tzinfo=None))[0].estimate == 4.0  # nothing learned: unchanged


def test_quality_compares_raw_and_corrected_without_grading_on_itself() -> None:
    """A forecast 25 % too high every day: the correction learned from the other days is better."""
    pairs = [DayPairs(date(2026, 11, 1) + timedelta(days=i), {11: 1.25, 12: 1.25}, {11: 1.0, 12: 1.0}) for i in range(20)]
    model = build_model({}, {}, pairs)
    assert model.recent_level == pytest.approx(1 + (0.8 - 1) * 20 / 30)

    def without(pair: DayPairs) -> SolarModel:
        shape, recent = hour_shape([p for p in pairs if p.day != pair.day])
        return SolarModel(hours=shape, recent_level=recent)

    out = quality(pairs, without, lambda day, hour: datetime(day.year, day.month, day.day, hour))
    assert out["raw"] == {"days": 20, "mean_error_kwh": 0.5, "bias_kwh": 0.5}
    assert out["corrected"]["mean_error_kwh"] < 0.2 and out["corrected"]["days"] == 20
