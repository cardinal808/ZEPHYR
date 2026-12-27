"""Hindsight: the day planned again with what was measured (VOORSTEL-plan-tegen-werkelijkheid-planner C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from zephyr_core.hindsight import hindsight
from zephyr_core.planner import Battery, PlannerSettings


def _day(soc: float, buy_at=lambda q: 0.10 if q < 24 else 0.40) -> list[dict]:
    start = datetime(2026, 12, 20, 0, 0, tzinfo=UTC)
    out = []
    for q in range(96):
        buy = buy_at(q)
        out.append(
            {
                "start": (start + timedelta(minutes=15 * q)).isoformat(),
                "buy": buy,
                "sell": buy - 0.05,
                "house_kwh": 0.1,
                "excluded_kwh": 0.0,
                "solar_kwh": 0.0,
                "soc": soc,
                "cost": 0.1 * buy,  # the battery did nothing: all use from the grid
            }
        )
    return out


def test_a_day_the_battery_stood_still_had_a_regret() -> None:
    battery = Battery(5.0, 2.4, 2.4, 0.9, 0.9)
    out = hindsight(_day(10.0), battery, PlannerSettings(), 10.0, 5.0 / 0.9)
    assert out is not None
    assert out["actual"] == pytest.approx(sum(0.1 * (0.10 if q < 24 else 0.40) for q in range(96)), abs=0.01)
    # Charging in the cheap night and delivering in the dear day would have saved a lot.
    assert out["regret"] > 0.5
    assert out["optimal"] < out["actual"]


def test_a_flat_price_leaves_no_regret_and_an_incomplete_day_none() -> None:
    battery = Battery(5.0, 2.4, 2.4, 0.9, 0.9)
    out = hindsight(_day(10.0, buy_at=lambda q: 0.25), battery, PlannerSettings(), 10.0, 5.0 / 0.9)
    assert out is not None and out["regret"] == pytest.approx(0.0, abs=0.01)
    assert hindsight(_day(10.0)[:50], battery, PlannerSettings(), 10.0, 5.0) is None
