"""What the charge in the battery cost: the two sensors and the panel's snapshot."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from custom_components.zephyr.core.costs import Pools
from custom_components.zephyr.ws_now import now_snapshot

from .conftest import FakeSets
from .test_costs import _setup


async def test_stored_cost_sensors_and_snapshot(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _setup(hass, fake_sets, freezer)
    costs = entry.runtime_data.costs
    assert costs is not None
    assert hass.states.get("sensor.zephyr_stored_energy_price").state == "unknown"  # nothing charged yet

    costs.pools = Pools(solar_kwh=1.0, grid_kwh=3.0, solar_value=0.05, grid_value=0.75)
    for listener in list(costs._listeners):
        listener()
    await hass.async_block_till_done()

    total = hass.states.get("sensor.zephyr_stored_energy_cost")
    assert float(total.state) == pytest.approx(0.8)
    assert total.attributes["unit_of_measurement"] == "EUR"
    assert total.attributes["kwh"] == pytest.approx(4.0)
    assert total.attributes["grid_cost"] == pytest.approx(0.75)
    price = hass.states.get("sensor.zephyr_stored_energy_price")
    assert float(price.state) == pytest.approx(0.2)
    assert price.attributes["unit_of_measurement"] == "EUR/kWh"

    snapshot = now_snapshot(hass, entry)["stored_cost"]
    assert snapshot["cost"] == pytest.approx(0.8) and snapshot["avg"] == pytest.approx(0.2)


async def test_price_out_follows_the_planner(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _setup(hass, fake_sets, freezer)
    runtime = entry.runtime_data
    assert runtime.costs is not None and runtime.planner is not None
    runtime.costs.pools = Pools(grid_kwh=9.0, grid_value=1.719)

    runtime.planner.outcome = None  # no plan: no estimate
    for listener in list(runtime.costs._listeners):
        listener()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.zephyr_stored_energy_price_out").state == "unknown"
    assert now_snapshot(hass, entry)["stored_cost"]["avg_out"] is None

    runtime.planner.outcome = SimpleNamespace(battery=SimpleNamespace(eta_in=0.9, eta_out=0.9))  # type: ignore[assignment]
    for listener in list(runtime.costs._listeners):
        listener()
    await hass.async_block_till_done()
    out = hass.states.get("sensor.zephyr_stored_energy_price_out")
    assert float(out.state) == pytest.approx(1.91 / 8.1, abs=1e-4)  # ÷ (0.9 × 0.9)
    assert out.attributes["estimate"] is True
    assert out.attributes["round_trip"] == pytest.approx(0.81)
    assert out.attributes["eta_in"] == 0.9 and out.attributes["eta_out"] == 0.9
    assert out.attributes["price_charged"] == pytest.approx(0.191)
    view = runtime.stored_cost()  # what the snapshot sends as stored_cost
    assert view is not None and view["avg_out"] == pytest.approx(1.91 / 8.1, abs=1e-5)
