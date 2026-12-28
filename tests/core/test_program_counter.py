"""28-12: runs of an appliance from its energy counter, without a smart plug."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from zephyr_core.appliances import learned_profile
from zephyr_core.program_counter import counter_runs

T0 = datetime(2026, 12, 28, 16, 52, tzinfo=UTC)


def _programme(start: datetime, steps: int, every_min: float = 13.5) -> list[tuple[datetime, float | None]]:
    """A programme counter: unknown, 0.0 at the start, +0.1 every ``every_min``, unknown at the end."""
    out: list[tuple[datetime, float | None]] = [(start - timedelta(hours=3), None), (start, 0.0)]
    for i in range(1, steps + 1):
        out.append((start + timedelta(minutes=every_min * i), round(0.1 * i, 1)))
    out.append((start + timedelta(minutes=every_min * steps + 12), None))
    return out


def test_a_programme_counter_gives_a_run() -> None:
    readings = _programme(T0, 10)
    runs, running = counter_runs(readings, "dryer_heat_pump", T0 + timedelta(hours=5))
    assert running is None and len(runs) == 1
    run = runs[0]
    assert run.start == T0 and run.kwh == pytest.approx(1.0)
    assert 145 <= run.minutes <= 150  # until unknown (147 min), at most one step after the last rise
    assert run.counted
    assert sum(run.profile) / 60_000 == pytest.approx(1.0, rel=0.02)
    assert max(run.profile) == pytest.approx(0.1 * 60_000 / 13.5, rel=0.01)  # ~444 W


def test_running_while_the_programme_counts() -> None:
    readings = _programme(T0, 10)[:6]  # up to the fourth step
    runs, running = counter_runs(readings, "washer", T0 + timedelta(minutes=60))
    assert runs == [] and running == T0
    # No rise for longer than the quiet time: ended.
    runs, running = counter_runs(readings, "washer", T0 + timedelta(minutes=54 + 31))
    assert running is None and len(runs) == 1


def test_a_counter_that_only_goes_up() -> None:
    """A total counter: a rise after a quiet spell is a start, one step before the first rise."""
    readings: list[tuple[datetime, float | None]] = [(T0 - timedelta(hours=2), 120.0)]
    for i in range(1, 9):
        readings.append((T0 + timedelta(minutes=15 * i), round(120.0 + 0.1 * i, 1)))
    readings.append((T0 + timedelta(hours=5), 120.8))
    runs, running = counter_runs(readings, "dishwasher", T0 + timedelta(hours=5))
    assert running is None and len(runs) == 1
    assert runs[0].start == T0 and runs[0].kwh == pytest.approx(0.8) and runs[0].minutes == 135


def test_too_little_for_the_kind_is_not_counted_and_learning_follows() -> None:
    small, _ = counter_runs(_programme(T0, 2), "dryer_condenser", T0 + timedelta(hours=5))
    assert small and not small[0].counted and small[0].reason == "too_small"
    runs = []
    for day in range(3):
        found, _ = counter_runs(_programme(T0 + timedelta(days=day), 10), "dryer_heat_pump", T0 + timedelta(days=day, hours=5))
        runs += found
    profile = learned_profile(runs)
    assert profile is not None and sum(profile) / 60_000 == pytest.approx(1.0, rel=0.02)


def test_unknown_and_unavailable_between_programmes_start_nothing() -> None:
    readings: list[tuple[datetime, float | None]] = [(T0 + timedelta(minutes=m), None) for m in range(0, 300, 7)]
    assert counter_runs(readings, "washer", T0 + timedelta(hours=6)) == ([], None)
