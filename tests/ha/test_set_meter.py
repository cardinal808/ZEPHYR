"""OPDRACHT-ac-meter-per-set §A, §D: an own AC meter per set, saved without a reload, its check
against the set's report, and ``set_meter_mismatch`` in the log after 10 minutes."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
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
    # OPDRACHT-set1-vermogenssensor-uit §2/§4: with one set its power sensor is off by ZEPHYR.
    assert one["power_sensor"] == "off" and one["power_entity"] == power and one["power_hours"] == 30
    assert one["meter"] is True  # the panel only waits for a stand-by when the set has a meter
    er.async_get(hass).async_update_entity(power, disabled_by=None)
    rows.pop(power)
    with patch.object(type(meters), "_hourly", return_value=rows):
        await client.send_json_auto_id({"type": "zephyr/battery_days"})
        one = (await client.receive_json())["result"]["sets"][0]
    assert one["power_sensor"] == "no_statistics" and one["power_hours"] == 0


async def test_the_efficiency_from_the_history_is_shown_first_and_used_after_the_button(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    """§B: the job reads 90 days of hourly statistics; the result is kept and shown; the planner
    uses it only after *Gebruiken in de planner*."""
    from unittest.mock import patch

    client = await hass_ws_client(hass)
    entry = await _install_with_p1(hass, fake_sets)
    meters = entry.runtime_data.set_meters
    key = next(iter(entry.runtime_data.coordinators))
    hass.states.async_set("sensor.socket_in", "120.5", ENERGY)
    hass.states.async_set("sensor.socket_out", "98.1", ENERGY)
    meter = {"energy_in_entity": "sensor.socket_in", "energy_out_entity": "sensor.socket_out"}
    await client.send_json_auto_id({"type": "zephyr/sets/update", "sets": [{"id": key, "meter": meter}]})
    assert (await client.receive_json())["success"]
    soc = meters._set_entity(key, "state_of_charge")
    from tests.core.test_set_meter import _cycles

    hours = _cycles(60, 0.75)
    rows = {
        "sensor.socket_in": {h.start: {"change": h.meter_in} for h in hours},
        "sensor.socket_out": {h.start: {"change": h.meter_out} for h in hours},
        soc: {h.start: {"mean": h.soc} for h in hours},
    }
    with patch.object(type(meters), "_hourly", return_value=rows):
        await client.send_json_auto_id({"type": "zephyr/sets/meter_history", "set_id": key})
        assert (await client.receive_json())["result"] == {"job": key}
        await hass.async_block_till_done()
    await client.send_json_auto_id({"type": "zephyr/sets/meter_history/status", "job": key})
    result = (await client.receive_json())["result"]["meter_history"]
    assert result["state"] == "done" and result["efficiency"] == 0.75 and result["in_use"] is False
    planner = entry.runtime_data.planner
    usable = meters.planner_efficiency(0.95, 0.9, 10.0)
    assert usable["source"] == "set"
    await client.send_json_auto_id({"type": "zephyr/sets/meter_history/use", "set_id": key, "use": True})
    assert (await client.receive_json())["result"]["meter_history"]["in_use"] is True
    usable = meters.planner_efficiency(0.95, 0.9, 10.0)
    assert usable["source"] == "history" and round(usable["eta_in"] * usable["eta_out"], 2) == 0.75
    # OPDRACHT-planner-rendement-splitsing §3: what the split was made of.
    split = meters.last_planner
    assert split is not None and split["source"] == "history" and split["rte_meter"] == 0.75
    assert split["learned_in"] == 0.95 and split["learned_out"] == 0.9 and split["ratio_used"] == 1.0  # 1.056: even
    assert [s["source"] for s in split["sets"].values()] == ["history"] and next(iter(split["sets"].values()))["share"] == 1.0
    one = next(iter(split["sets"].values()))
    assert one["history_share"] == 1.0 and one["live_share"] is None and one["history_days"] is not None
    basis = meters.basis_of(key)
    assert basis is not None and basis["history_days"] == one["history_days"] and basis["history_share"] == 1.0
    # §1: a one-sided SOC correction (in 0.89, out without days 1.0) does not skew the split; the
    # set's reports do.
    usable = meters.planner_efficiency(0.93 * 0.89, 0.92, 10.0, (0.93, 0.92))
    assert meters.last_planner["ratio_used"] == round(0.93 / 0.92, 4) and usable["eta_in"] > usable["eta_out"]
    assert round(usable["eta_in"] * usable["eta_out"], 2) == 0.75
    if planner is not None:
        await planner.async_wait()
    battery = planner.outcome.battery if planner is not None and planner.outcome is not None else None
    if battery is not None:  # the plan runs with it (one set: all of the capacity)
        assert round(battery.eta_in * battery.eta_out, 2) == 0.75
    # Kept over a reload.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.set_meters.history[key]["in_use"] is True


async def test_the_small_power_measurement_checks_with_the_set_meters(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """§D: every set has a power meter: the measurement uses those (``reference: set_meter``)."""
    entry = await _install_with_p1(hass, fake_sets)
    control = entry.runtime_data.control
    small = control.small_power
    assert small._reference() == "p1"
    hass.states.async_set("sensor.socket_power", "0", POWER)
    for key in entry.runtime_data.coordinators:
        entry.runtime_data.set_meters.load(key, {"power_mode": "signed", "power_entity": "sensor.socket_power"})
    assert small._reference() == "set_meter"
