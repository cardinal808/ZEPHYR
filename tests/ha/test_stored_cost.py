"""What the charge in the battery cost: the two sensors and the panel's snapshot."""

from __future__ import annotations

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
