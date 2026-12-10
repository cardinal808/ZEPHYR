"""OPDRACHT-ac-meter-per-set §A, §D: an own AC meter per set, saved without a reload, its check
against the set's report, and ``set_meter_mismatch`` in the log after 10 minutes."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics

from .conftest import FakeSets
from .test_shadow import _install_with_p1

POWER = {"unit_of_measurement": "W", "device_class": "power", "state_class": "measurement"}
ENERGY = {"unit_of_measurement": "kWh", "device_class": "energy", "state_class": "total_increasing"}


async def _sets(client: object) -> list[dict[str, object]]:
    await client.send_json_auto_id({"type": "zephyr/sets"})  # type: ignore[attr-defined]
    return (await client.receive_json())["result"]["sets"]  # type: ignore[attr-defined,no-any-return]


async def test_a_set_meter_is_saved_checked_and_reports_a_mismatch(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    entry = await _install_with_p1(hass, fake_sets)
    key = next(iter(entry.runtime_data.coordinators))
    assert (await _sets(client))[0]["meter"] is None
    hass.states.async_set("sensor.socket_power", "0", POWER)
    hass.states.async_set("sensor.socket_in", "120.5", ENERGY)
    hass.states.async_set("sensor.socket_out", "98.1", ENERGY)
    meter = {
        "power_mode": "signed",
        "power_entity": "sensor.socket_power",
        "energy_in_entity": "sensor.socket_in",
        "energy_out_entity": "sensor.socket_out",
    }
    await client.send_json_auto_id({"type": "zephyr/sets/update", "sets": [{"id": key, "meter": meter}]})
    result = (await client.receive_json())["result"]
    assert result["reload"] is False
    await hass.async_block_till_done()
    coordinator = entry.runtime_data.coordinators[key]
    assert entry.subentries[coordinator.subentry_id].data["meter"]["power_entity"] == "sensor.socket_power"
    view = (await _sets(client))[0]["meter"]
    assert view["power_mode"] == "signed" and view["check"]["energy_in"]["ok"] is True
    # Removed again.
    await client.send_json_auto_id({"type": "zephyr/sets/update", "sets": [{"id": key, "meter": None}]})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    assert "meter" not in entry.subentries[coordinator.subentry_id].data
    assert (await _sets(client))[0]["meter"] is None
    # Again, and the meter far from the set's report for 10 minutes: logged once, in the diagnostics.
    await client.send_json_auto_id({"type": "zephyr/sets/update", "sets": [{"id": key, "meter": meter}]})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    set_w = entry.runtime_data.set_meters._set_power(key)
    assert set_w is not None
    hass.states.async_set("sensor.socket_power", str(set_w + 500), POWER)
    for _ in range(22):
        freezer.tick(timedelta(seconds=30))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        hass.states.async_set("sensor.socket_power", str((entry.runtime_data.set_meters._set_power(key) or 0) + 500), POWER)
    events = [e for e in entry.runtime_data.control.log if e.get("event") == "set_meter_mismatch"]
    assert len(events) == 1 and events[0]["diff_w"] == 500
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    meters = diagnostics["set_meters"]
    assert next(iter(meters.values()))["power_mode"] == "signed" and "sensor." not in str(meters)


async def test_the_meter_efficiency_on_the_battery_screen(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    """§C: ``week.efficiency_meter`` and per set the meter efficiency and the stand-by, from HA's
    hourly statistics of the meter and the set's own sensors."""
    from datetime import UTC, datetime
    from unittest.mock import patch

    client = await hass_ws_client(hass)
    entry = await _install_with_p1(hass, fake_sets)
    meters = entry.runtime_data.set_meters
    key = next(iter(entry.runtime_data.coordinators))
    meters.load(key, {"energy_in_entity": "sensor.socket_in", "energy_out_entity": "sensor.socket_out"})
    soc = meters._set_entity(key, "state_of_charge")
    power = meters._set_entity(key, "power")
    assert soc and power
    capacity = entry.runtime_data.coordinators[key].snapshot().capacity_kwh
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    hours = [t0 + timedelta(hours=i) for i in range(30)]
    # 10 kWh in and 8.4 out in the first 20 hours, then 10 rest hours of 12 W stand-by; SoC 50 % at both ends.
    rows = {
        "sensor.socket_in": {h: {"change": 0.5 if i < 20 else 0.012} for i, h in enumerate(hours)},
        "sensor.socket_out": {h: {"change": 0.42 if i < 20 else 0.0} for i, h in enumerate(hours)},
        soc: {h: {"mean": 50.0} for h in hours},
        power: {h: {"mean": 400.0 if i < 20 else 2.0} for i, h in enumerate(hours)},
    }
    # The stand-by eats the in-energy of the rest hours too: 10 kWh + 0.12 kWh in, 8.4 out.
    with patch.object(type(meters), "_hourly", return_value=rows):
        await client.send_json_auto_id({"type": "zephyr/battery_days"})
        result = (await client.receive_json())["result"]
    assert capacity > 0
    assert result["week"]["meter_sets"] == 1
    assert result["week"]["efficiency_meter"] == round(8.4 / 10.12, 3)
    one = result["sets"][0]
    assert one["efficiency_meter"] == round(8.4 / 10.12, 3) and one["standby_w"] == 12
