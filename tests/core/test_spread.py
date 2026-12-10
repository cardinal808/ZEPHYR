"""OPDRACHT-ui-prijsverschil-maat: the n dearest minus the n cheapest quarters, and the break-even."""

from __future__ import annotations

import pytest

from zephyr_core.spread import day_spread


def test_the_example_of_the_opdracht() -> None:
    quarters = [(0.25, 0.10)] * 16 + [(0.35, 0.18)] * 64 + [(0.45, 0.26)] * 16
    s = day_spread(quarters, usable_kwh=9.6, charge_kw=2.4, eta=0.93 * 0.93, wear_cost=0.01, grid_charge_cost=0.01)
    assert s is not None
    assert s["n"] == 16 and s["low_avg"] == pytest.approx(0.25) and s["high_avg"] == pytest.approx(0.45)
    assert s["diff"] == pytest.approx(0.20)
    assert s["break_even"] == pytest.approx(0.059, abs=0.001)
    assert s["pays"] is True
    assert s["market_pct"] == 160


def test_n_has_a_floor_and_a_ceiling() -> None:
    flat = [(0.30, None)] * 96
    small = day_spread(flat, usable_kwh=0.5, charge_kw=2.4, eta=0.86, wear_cost=0.0, grid_charge_cost=0.0)
    assert small is not None and small["n"] == 4 and small["pays"] is False and small["market_pct"] is None
    big = day_spread(flat, usable_kwh=100, charge_kw=1.0, eta=0.86, wear_cost=0.0, grid_charge_cost=0.0)
    assert big is not None and big["n"] == 48


def test_no_battery_or_no_quarters_gives_none() -> None:
    assert day_spread([], 9.6, 2.4, 0.86, 0, 0) is None
    assert day_spread([(0.3, 0.1)] * 96, 9.6, 0.0, 0.86, 0, 0) is None
