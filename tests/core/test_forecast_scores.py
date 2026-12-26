"""Forecast scores per source and day (VOORSTEL-plan-tegen-werkelijkheid-planner D)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from zephyr_core.forecast_scores import load_day, price_day, solar_day, summary

DAY = date(2026, 12, 20)


def _run(day: str, offset: float) -> dict:
    start = datetime(2026, 12, 20, 0, 0, tzinfo=UTC)
    return {"day": day, "slots": [[(start + timedelta(minutes=15 * i)).isoformat(), 0.10 + offset] for i in range(96)]}


def test_the_price_error_per_source_and_day_ahead() -> None:
    runs = {
        "jeroen": [_run("2026-12-19", 0.02), _run("2026-12-18", 0.04)],
        "dyntarnl": [_run("2026-12-19", -0.01)],
        "epex": [_run("2026-12-17", 0.0)],  # three days before: not scored
    }
    out = price_day(runs, lambda moment: 0.10, DAY, UTC)
    assert out["jeroen"]["1"] == {"mae": pytest.approx(0.02), "bias": pytest.approx(0.02), "quarters": 96}
    assert out["jeroen"]["2"]["mae"] == pytest.approx(0.04)
    assert out["dyntarnl"]["1"]["bias"] == pytest.approx(-0.01)
    assert "epex" not in out
    assert price_day(runs, lambda moment: None, DAY, UTC) == {}  # no real prices: nothing


def test_solar_use_and_the_summary() -> None:
    solar = solar_day({10: 1.0, 11: 2.0}, {10: 0.5, 11: 2.5, 12: 0.2})
    assert solar is not None and solar["mae_kwh_h"] == pytest.approx((0.5 + 0.5 + 0.2) / 3, abs=0.001)
    load = load_day({"ahead_quarters": 96, "ahead_load_abs_err": 4.8, "ahead_load_kwh": 10, "ahead_actual_load_kwh": 11})
    assert load is not None and load["mae_kwh_q"] == pytest.approx(0.05)
    assert load_day({"quarters": 96}) is None
    days = [{"price": {"jeroen": {"1": {"mae": 0.02}}}, "solar": solar, "load": load}, {"price": {"jeroen": {"1": {"mae": 0.04}}}}]
    total = summary(days)
    assert total["price"]["jeroen"]["1"] == {"mean": pytest.approx(0.03), "days": 2}
    assert total["solar"]["days"] == 1 and total["load"]["days"] == 1
