"""What the charge in the battery cost: total and average price from the cost log's pools."""

from __future__ import annotations

import datetime as dt

import pytest

from zephyr_core.costs import Pools, QuarterInput, Tariffs, evaluate

UTC = dt.UTC
T = Tariffs(energy_tax=0.09161, vat=21.0, markup_import=0.0165, markup_export=0.0)
NIGHT = dt.datetime(2027, 3, 1, 2, tzinfo=UTC)  # after net metering: export at the market price
NOON = dt.datetime(2027, 3, 1, 12, tzinfo=UTC)
EVENING = dt.datetime(2027, 3, 1, 18, tzinfo=UTC)


def q(start: dt.datetime, **kw: float | None) -> QuarterInput:
    values: dict[str, float | None] = {
        "import_kwh": 0.0,
        "export_kwh": 0.0,
        "charge_kwh": 0.0,
        "discharge_kwh": 0.0,
        "solar_kwh": 0.0,
        "market": 0.10,
    }
    values.update(kw)
    return QuarterInput(start=start, minutes=15, **values)  # type: ignore[arg-type]


def test_empty_battery_has_no_average() -> None:
    view = Pools().stored_cost()
    assert view["kwh"] == 0.0 and view["cost"] == 0.0 and view["avg"] is None


def test_grid_and_solar_charge_give_a_weighted_average() -> None:
    pools = Pools()
    evaluate(q(NIGHT, import_kwh=2.0, charge_kwh=2.0, market=0.05), T, pools)
    evaluate(q(NOON, solar_kwh=1.0, charge_kwh=1.0, market=0.08), T, pools)
    view = pools.stored_cost()
    grid = 2.0 * T.buy(0.05)
    solar = 1.0 * T.sell(0.08, NOON)[0]
    assert view["kwh"] == pytest.approx(3.0)
    assert view["grid_cost"] == pytest.approx(grid, abs=1e-4)
    assert view["solar_cost"] == pytest.approx(solar, abs=1e-4)
    assert view["cost"] == pytest.approx(grid + solar, abs=1e-4)
    assert view["avg"] == pytest.approx((grid + solar) / 3.0, abs=1e-5)


def test_delivering_keeps_the_average_and_lowers_the_total() -> None:
    pools = Pools()
    evaluate(q(NIGHT, import_kwh=2.0, charge_kwh=2.0, market=0.05), T, pools)
    before = pools.stored_cost()
    evaluate(q(EVENING, discharge_kwh=1.0, market=0.30), T, pools)
    after = pools.stored_cost()
    assert after["kwh"] == pytest.approx(1.0)
    assert after["avg"] == pytest.approx(before["avg"], abs=1e-5)
    assert after["cost"] == pytest.approx(before["cost"] / 2, abs=1e-4)


def test_a_few_wh_give_no_average() -> None:
    view = Pools(grid_kwh=0.01, grid_value=0.003).stored_cost()
    assert view["avg"] is None and view["cost"] == pytest.approx(0.003)
