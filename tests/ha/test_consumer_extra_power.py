"""#888: a large consumer with more power meters and counters (a heat pump with a backup heater):
both count live as not from the battery and in the kWh taken out of the house profile."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from .conftest import FakeSets
from .test_shadow import _install_with_p1

ENERGY = {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"}
POWER = {"device_class": "power", "unit_of_measurement": "W"}
pytestmark = pytest.mark.usefixtures("aircos_list_save")  # audit 5.3: see list_save

HP = {"name": "Warmtepomp", "kind": "heat_pump", "not_from_battery": True}


async def _send(client: Any, **msg: Any) -> Any:
    await client.send_json_auto_id(msg)
    return (await client.receive_json())["result"]


async def test_the_backup_heater_counts_live_and_in_the_kwh(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    from custom_components.zephyr.websocket_api import stroom_view

    for entity, value in (("sensor.hp_kwh", "100.0"), ("sensor.heater_kwh", "20.0")):
        hass.states.async_set(entity, value, ENERGY)
    hass.states.async_set("sensor.hp_w", "800", POWER)
    hass.states.async_set("sensor.heater_w", "2.4", {"device_class": "power", "unit_of_measurement": "kW"})
    client = await hass_ws_client(hass)
    entry = await _install_with_p1(hass, fake_sets)
    hp = {
        **HP,
        "energy_entity": "sensor.hp_kwh",
        "energy_entities": ["sensor.hp_kwh", "sensor.heater_kwh"],
        "power_entity": "sensor.hp_w",
        "extra_power": ["sensor.heater_w"],
    }
    assert (await _send(client, type="zephyr/aircos/update", aircos=[hp]))["ok"]
    await hass.async_block_till_done()
    control = entry.runtime_data.control
    load = next(iter(control.excluded.loads.values()))
    import time

    # Live: compressor 800 W + element 2.4 kW.
    assert load.power(time.monotonic()) == pytest.approx(3200)
    view = stroom_view(entry)
    row = next(d for d in view["devices"] if d["kind"] == "heat_pump")
    assert row["excluded_w"] == 3200 and row["extra_power_w"] == {"sensor.heater_w": 2400}
    assert row["power_entity"] == "sensor.hp_w"
    # The element away: its last value for 5 minutes, then only the compressor.
    hass.states.async_set("sensor.heater_w", "unavailable", {})
    await hass.async_block_till_done()
    assert load.power(time.monotonic()) == pytest.approx(3200)
    load._extra["sensor.heater_w"] = (2400.0, time.monotonic() - 400)
    assert load.power(time.monotonic()) == pytest.approx(800)

    # kWh: the steps of both counters are taken out of the house profile.
    costs = entry.runtime_data.costs
    boundary = dt_util.now().replace(second=0, microsecond=0)
    await costs.async_close(boundary)
    freezer.tick(timedelta(seconds=500))
    hass.states.async_set("sensor.hp_kwh", "100.2", ENERGY)
    hass.states.async_set("sensor.heater_kwh", "20.5", ENERGY)
    await hass.async_block_till_done()
    record = await costs.async_close(boundary + timedelta(minutes=15))
    assert record["excluded_kwh"] == pytest.approx(0.7)

    # In the list of consumers, and kept on a save that does not send it.
    consumers = (await _send(client, type="zephyr/consumers"))["consumers"]
    row = next(c for c in consumers if c["name"] == "Warmtepomp")
    assert row["entities"]["extra_power"] == ["sensor.heater_w"]
    result = await _send(client, type="zephyr/consumers/update", consumer={"id": row["id"], "kind": "heat_pump", "name": "WP"})
    assert result["ok"], result
    await hass.async_block_till_done()
    consumers = (await _send(client, type="zephyr/consumers"))["consumers"]
    assert next(c for c in consumers if c["name"] == "WP")["entities"]["extra_power"] == ["sensor.heater_w"]


async def test_an_extra_power_meter_must_be_power_and_not_of_another_consumer(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    for entity in ("sensor.hp_kwh", "sensor.ev_kwh"):
        hass.states.async_set(entity, "1.0", ENERGY)
    hass.states.async_set("sensor.hp_w", "0", POWER)
    hass.states.async_set("sensor.ev_w", "0", POWER)
    hass.states.async_set("sensor.heater_a", "0", {"device_class": "current", "unit_of_measurement": "A"})
    client = await hass_ws_client(hass)
    await _install_with_p1(hass, fake_sets)
    ev = {"name": "Laadpaal", "kind": "ev", "energy_entity": "sensor.ev_kwh", "power_entity": "sensor.ev_w"}
    assert (await _send(client, type="zephyr/aircos/update", aircos=[ev]))["ok"]
    await hass.async_block_till_done()
    base = {"name": "Warmtepomp", "kind": "heat_pump", "entities": {"energy": "sensor.hp_kwh", "power": "sensor.hp_w"}}
    taken = {**base, "entities": {**base["entities"], "extra_power": ["sensor.ev_w"]}}
    assert (await _send(client, type="zephyr/consumers/update", consumer=taken))["errors"] == {"entities.extra_power": "in_use"}
    amps = {**base, "entities": {**base["entities"], "extra_power": ["sensor.heater_a"]}}
    assert (await _send(client, type="zephyr/consumers/update", consumer=amps))["errors"] == {"entities.extra_power": "not_power"}
