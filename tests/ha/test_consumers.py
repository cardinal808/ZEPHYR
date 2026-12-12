"""OPDRACHT-ui-verbruikers-een-lijst step 1: appliances and large consumers as one list."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import FakeSets
from .test_appliances import PLUG, _add
from .test_planner import PRICE, _set_prices, _setup, _test_day  # noqa: F401 (_test_day: autouse)

ENERGY = {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"}
POWER = {"unit_of_measurement": "W", "device_class": "power"}


async def _ws(client: Any, **msg: Any) -> Any:
    await client.send_json_auto_id(msg)
    reply = await client.receive_json()
    assert reply["success"], reply
    return reply["result"]


async def _start(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any) -> tuple[Any, Any]:
    client = await hass_ws_client(hass)
    _set_prices(hass)
    hass.states.async_set(PLUG, "0", POWER)
    hass.states.async_set("sensor.ev_kwh", "5.0", ENERGY)
    hass.states.async_set("sensor.ev_w", "0", POWER)
    hass.states.async_set("sensor.lamp_w", "3", POWER)
    entry = await _setup(hass, fake_sets, freezer, (9, 0), price_entity=PRICE)
    await _add(hass, entry, "Vaatwasser", "dishwasher", power_entity=PLUG, window_from="08:00:00", window_until="20:00:00")
    await _ws(client, type="zephyr/aircos/update", aircos=[{"name": "Laadpaal", "kind": "ev", "energy_entity": "sensor.ev_kwh"}])
    await hass.async_block_till_done()
    return client, entry


async def test_one_list_with_the_standards(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    client, _entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    view = await _ws(client, type="zephyr/consumers")
    rows = {c["name"]: c for c in view["consumers"]}
    dish, ev = rows["Vaatwasser"], rows["Laadpaal"]
    assert dish["plan_mode"] == "run" and dish["store"] == "appliance"
    assert (dish["time_mode"], dish["time"]) == ("ready", "23:59")  # the old parts of the day, up to the evening
    assert dish["entities"]["power"] == PLUG and "plan_mode.run" not in dish["needs"]
    assert ev["plan_mode"] == "external" and ev["forecast"] == "irregular" and ev["not_from_battery"] is True
    assert ev["needs"]["plan_mode.run"] == ["power_meter"] and ev["needs"]["excluded_modes"] == ["climate_entity"]
    assert view["kinds"]["ev"]["plan_mode"] == "external" and view["kinds"]["dishwasher"]["time_mode"] == "cheapest"


async def test_time_mode_and_plannable_other(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    dish = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["name"] == "Vaatwasser")
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "ready", "time": "07:00"}
    )
    assert reply["ok"] and reply["id"] == dish["id"] and not reply["moved"]
    await hass.async_block_till_done()
    appliance = entry.runtime_data.appliances.appliances[dish["id"]]
    assert appliance.time_mode == "ready" and appliance.parts == []
    now = dt_util.now()
    start, end = appliance.window(now)
    assert start == now and end.hour == 7 and end > now  # done by 07:00 tomorrow
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "start", "time": "13:30"}
    )
    await hass.async_block_till_done()
    appliance = entry.runtime_data.appliances.appliances[dish["id"]]
    start, end = appliance.window(dt_util.now())
    assert (start.hour, start.minute) == (13, 30) and end > start
    # A new plug of kind other: not planned (house use) until *Plannable*.
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"kind": "other", "name": "Sauna", "plan_mode": "run", "entities": {"power": "sensor.lamp_w"}},
    )
    assert reply["ok"]
    await hass.async_block_till_done()
    sauna = entry.runtime_data.appliances.appliances[reply["id"]]
    assert sauna.plannable and sauna.plan_mode == "run" and not sauna.base_load(dt_util.utcnow())
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": reply["id"], "kind": "other", "plan_mode": "none"})
    await hass.async_block_till_done()
    assert reply["ok"] and not reply["moved"]
    assert entry.runtime_data.appliances.appliances[reply["id"]].plan_mode == "none"


async def test_moving_between_the_stores_and_removing(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    client, _entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    rows = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    # An appliance of kind other, not planned, measured per hour: it moves to the large consumers.
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"id": rows["Vaatwasser"]["id"], "kind": "heat_pump", "entities": {"energy": "sensor.ev_kwh"}, "forecast": "learn"},
    )
    assert reply["ok"] and reply["moved"] and reply["id"] != rows["Vaatwasser"]["id"], reply
    await hass.async_block_till_done()
    names = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert names["Vaatwasser"]["store"] == "consumer" and names["Vaatwasser"]["kind"] == "heat_pump"
    # A large consumer without a meter for its plan: an error, nothing changed.
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": names["Laadpaal"]["id"], "kind": "other", "plan_mode": "run"})
    assert reply == {"ok": False, "errors": {"plan_mode": "needs_meter"}}
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": names["Laadpaal"]["id"], "kind": "ev", "plan_mode": "run"})
    assert reply["errors"] == {"plan_mode": "not_for_kind"}
    await client.send_json_auto_id({"type": "zephyr/consumers/remove", "consumer_id": names["Vaatwasser"]["id"]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    left = [c["name"] for c in (await _ws(client, type="zephyr/consumers"))["consumers"]]
    assert left == ["Laadpaal"]


async def test_a_consumer_of_zephyr_control_is_not_removed(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    options = dict(entry.options)
    options["excluded_aircos"] = [{**options["excluded_aircos"][0], "by": "zephyr_control"}]
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done()
    ident = options["excluded_aircos"][0]["id"]
    await client.send_json_auto_id({"type": "zephyr/consumers/remove", "consumer_id": ident})
    reply = await client.receive_json()
    assert not reply["success"] and reply["error"]["code"] == "owned_by_control"
