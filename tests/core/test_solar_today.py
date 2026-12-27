"""The rest of today's solar forecast set by today's production so far (core.solar_today)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from zephyr_core.solar_history import ForecastPeriod
from zephyr_core.solar_today import FACTOR_RANGE, adjust_today, expected_kwh, today_factor


def _day(kw: float = 2.0) -> list[ForecastPeriod]:
    """Half-hour periods of 2026-06-01 (UTC) from 6:00 to 20:00 at ``kw``, and one of the next day."""
    start = datetime(2026, 6, 1, 6, tzinfo=UTC)
    out = [ForecastPeriod((start + timedelta(minutes=30 * i)).isoformat(), kw, kw * 0.5, kw * 1.2) for i in range(28)]
    out.append(ForecastPeriod(datetime(2026, 6, 2, 12, tzinfo=UTC).isoformat(), kw, None, None))
    return out


def _local(t: datetime) -> datetime:
    return t.astimezone(UTC)


def test_expected_counts_parts_of_periods() -> None:
    periods = _day()
    assert expected_kwh(periods, datetime(2026, 6, 1, 0, tzinfo=UTC), datetime(2026, 6, 1, 9, 15, tzinfo=UTC)) == 6.5


def test_factor_follows_production_once_enough_was_forecast() -> None:
    periods = _day()
    since, now = datetime(2026, 6, 1, 0, tzinfo=UTC), datetime(2026, 6, 1, 10, tzinfo=UTC)
    # 8 kWh forecast so far, 6 produced: 0.75, in full (more than 2 kWh forecast).
    assert today_factor(periods, since, now, 6.0)["factor"] == 0.75
    # Far more than forecast: no more than the top of the range.
    assert today_factor(periods, since, now, 40.0)["factor"] == FACTOR_RANGE[1]


def test_factor_damped_early_and_one_without_forecast() -> None:
    periods = _day()
    since = datetime(2026, 6, 1, 0, tzinfo=UTC)
    # 6:30: 1 kWh forecast, nothing produced: half the way (weight 0.5) to 0.
    early = today_factor(periods, since, datetime(2026, 6, 1, 6, 30, tzinfo=UTC), 0.0)
    assert early["weight"] == 0.5 and early["factor"] == FACTOR_RANGE[0]
    # 6:15: 0.5 kWh forecast (weight 0.25), 0.6 produced (ratio 1.2): a quarter of the way, 1.05.
    assert today_factor(periods, since, datetime(2026, 6, 1, 6, 15, tzinfo=UTC), 0.6)["factor"] == 1.05
    # Before the sun: nothing to go by.
    assert today_factor(periods, since, datetime(2026, 6, 1, 5, tzinfo=UTC), 0.0)["factor"] == 1.0
    # A counter that started again (lower now than this morning): no factor.
    assert today_factor(periods, since, datetime(2026, 6, 1, 10, tzinfo=UTC), -3.0)["factor"] == 1.0


def test_adjust_only_the_rest_of_today() -> None:
    periods = _day()
    now = datetime(2026, 6, 1, 10, 10, tzinfo=UTC)
    out = adjust_today(periods, 0.5, now, _local)
    by_start = {p.start: p for p in out}
    assert by_start[datetime(2026, 6, 1, 9, 30, tzinfo=UTC).isoformat()].estimate == 2.0  # past
    going_on = by_start[datetime(2026, 6, 1, 10, tzinfo=UTC).isoformat()]
    assert going_on.estimate == 1.0 and going_on.estimate10 == 0.5 and going_on.estimate90 == 1.2
    assert by_start[datetime(2026, 6, 1, 19, 30, tzinfo=UTC).isoformat()].estimate == 1.0
    assert by_start[datetime(2026, 6, 2, 12, tzinfo=UTC).isoformat()].estimate == 2.0  # tomorrow
    assert adjust_today(periods, 1.0, now, _local) == periods
