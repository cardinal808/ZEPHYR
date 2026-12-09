"""OPDRACHT-teller-dag-corrigeren §2: rebuilding a day's counter values."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.zephyr.core.cost_repair import estimate_quarters, hourly_totals, quarters_from_statistics, remove_jumps
from custom_components.zephyr.core.solar_history import SolarHistory

Q = timedelta(minutes=15)
T0 = datetime(2026, 11, 25, 10, 0, tzinfo=UTC)


def _five(start: datetime, per_quarter: list[float]) -> list[tuple[datetime, float]]:
    return [(start + Q * i + timedelta(minutes=5 * j), v / 3) for i, v in enumerate(per_quarter) for j in range(3)]


def test_five_minute_rows_make_whole_quarters() -> None:
    starts = [T0 + Q * i for i in range(4)]
    out = quarters_from_statistics({"a": _five(T0, [0.3, 0.6, 0.0, 0.9])}, {}, starts, {})
    assert out == {starts[0]: pytest.approx(0.3), starts[1]: pytest.approx(0.6), starts[2]: 0.0, starts[3]: pytest.approx(0.9)}


def test_two_counters_add_up_and_need_both() -> None:
    starts = [T0, T0 + Q]
    rows = {"a": _five(T0, [0.3, 0.3]), "b": _five(T0, [0.6])}  # b has only the first quarter
    out = quarters_from_statistics(rows, {}, starts, {})
    assert out == {T0: pytest.approx(0.9)}


def test_an_hour_is_spread_by_the_shape() -> None:
    starts = [T0 + Q * i for i in range(4)]
    shape = {starts[0]: 0.0, starts[1]: 1.0, starts[2]: 1.0, starts[3]: 2.0}
    out = quarters_from_statistics({}, {"a": [(T0, 2.0)]}, starts, shape)
    assert out == {starts[0]: 0.0, starts[1]: 0.5, starts[2]: 0.5, starts[3]: 1.0}


def test_an_hour_fills_only_what_the_five_minute_rows_left() -> None:
    starts = [T0 + Q * i for i in range(4)]
    out = quarters_from_statistics({"a": _five(T0, [0.4])}, {"a": [(T0, 1.0)]}, starts, {})
    assert out[starts[0]] == pytest.approx(0.4)
    assert [out[q] for q in starts[1:]] == [pytest.approx(0.2)] * 3


def test_a_jump_gets_its_neighbours() -> None:
    values = {T0: 0.4, T0 + Q: 139.0, T0 + 2 * Q: 0.6}
    out, jumps = remove_jumps(values, 1.8)
    assert jumps == 1
    assert out[T0 + Q] == pytest.approx(0.5)


def test_an_estimate_uses_the_same_quarter_around_it() -> None:
    history = {T0 - timedelta(days=1): 0.4, T0 + timedelta(days=2): 0.8, T0 - timedelta(days=3): 50.0}
    out = estimate_quarters(history, [T0, T0 + Q], {T0: True, T0 + Q: False}, 1.8)
    assert out == {T0: pytest.approx(0.6), T0 + Q: 0.0}


def test_hourly_totals_and_the_solar_history_override() -> None:
    hours = hourly_totals({T0: 0.25, T0 + Q: 0.25, T0 + 4 * Q: 1.0}, lambda m: m)
    assert hours == {10: 0.5, 11: 1.0}
    history = SolarHistory(days={"2026-11-25": {"counter": {"0": 100.0, "12": 239.0}}})
    history.set_repair("2026-11-25", hours)
    assert sum(history.production_per_hour("2026-11-25").values()) == pytest.approx(1.5)
    assert history.summary()[-1]["actual_kwh"] == pytest.approx(1.5)
    history.set_repair("2026-11-25", None)
    assert history.summary()[-1]["actual_kwh"] is None
