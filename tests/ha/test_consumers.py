"""OPDRACHT-ui-verbruikers-een-lijst step 1: appliances and large consumers as one list."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import FakeSets
from .test_appliances import PLUG, _add
from .test_planner import PRICE, _set_prices, _setup, _test_day  # noqa: F401 (_test_day: autouse)

pytestmark = pytest.mark.usefixtures("aircos_list_save")  # audit 5.3: see list_save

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
    # OPDRACHT-apparaat-niet-voor-backend: *Niet vóór* 20:00 with *Klaar om* 07:00 (the clock is at 09:00).
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "ready", "time": "07:00", "time_from": "20:00"},
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    appliance = entry.runtime_data.appliances.appliances[dish["id"]]
    start, end = appliance.window(dt_util.now())
    assert (start.hour, start.minute) == (20, 0) and end.hour == 7 and end - start == timedelta(hours=11)
    listed = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["id"] == dish["id"])
    assert (listed["time_mode"], listed["time"], listed["time_from"]) == ("ready", "07:00", "20:00")
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "ready", "time_from": None}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.appliances.appliances[dish["id"]].time_from is None
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "start", "time": "13:30"}
    )
    await hass.async_block_till_done()
    appliance = entry.runtime_data.appliances.appliances[dish["id"]]
    start, end = appliance.window(dt_util.now())
    assert (start.hour, start.minute) == (13, 30) and end > start
    assert "time_from" not in entry.subentries[dish["id"]].data  # only with *Klaar om*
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
    assert reply["ok"] and reply["moved"] and reply["id"] == rows["Vaatwasser"]["id"], reply  # step 3: the same id
    await hass.async_block_till_done()
    names = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert names["Vaatwasser"]["store"] == "consumer" and names["Vaatwasser"]["kind"] == "heat_pump"
    # And back to per run: still the same id, an appliance again.
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": rows["Vaatwasser"]["id"], "kind": "dishwasher", "entities": {"power": PLUG}}
    )
    assert reply["ok"] and reply["moved"] and reply["id"] == rows["Vaatwasser"]["id"], reply
    await hass.async_block_till_done()
    names = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert names["Vaatwasser"]["store"] == "appliance" and names["Vaatwasser"]["plan_mode"] == "run"
    assert rows["Vaatwasser"]["id"] in _entry.runtime_data.appliances.appliances
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"id": rows["Vaatwasser"]["id"], "kind": "heat_pump", "entities": {"energy": "sensor.ev_kwh"}, "forecast": "learn"},
    )
    await hass.async_block_till_done()
    names = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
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
    from custom_components.zephyr.consumer_store import consumer_subentries

    sub = consumer_subentries(entry)[0]
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, "by": "zephyr_control"})
    await hass.async_block_till_done()
    ident = sub.subentry_id
    await client.send_json_auto_id({"type": "zephyr/consumers/remove", "consumer_id": ident})
    reply = await client.receive_json()
    assert not reply["success"] and reply["error"]["code"] == "owned_by_control"


async def test_a_water_heater_is_planned_as_kwh_per_day(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-ui-verbruikers-een-lijst §2: a water heater gets a request of its own for what is
    left of its day (the cheapest hours, or before *Hot at*), entities, and with *ZEPHYR switches
    the plug* its switch follows the plan."""
    from pytest_homeassistant_custom_component.common import async_mock_service

    calls_on = async_mock_service(hass, "homeassistant", "turn_on")
    calls_off = async_mock_service(hass, "homeassistant", "turn_off")
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    hass.states.async_set("sensor.boiler_kwh", "100.0", ENERGY)
    hass.states.async_set("sensor.boiler_w", "0", POWER)
    hass.states.async_set("switch.boiler", "off")
    view = await _ws(client, type="zephyr/consumers")
    assert view["kinds"]["boiler_heatpump"]["interruptible"] is False
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={
            "kind": "boiler_electric",
            "name": "Boiler",
            "entities": {"power": "sensor.boiler_w", "energy": "sensor.boiler_kwh", "switch": "switch.boiler"},
            "power_w": 2000,
            "kwh_per_day": 4,
        },
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    ident = reply["id"]
    flexible = entry.runtime_data.flexible
    request = flexible.requests[ident]
    midnight = (dt_util.now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    assert request.energy_kwh == 4.0 and request.deadline == dt_util.as_utc(midnight) and request.interruptible
    assert request.min_w == request.max_w == 2000 and request.consumer == ident
    row = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["id"] == ident)
    assert row["plan_mode"] == "energy" and row["entities"]["switch"] == "switch.boiler" and row["kwh_per_day"] == 4
    # Used 1.5 kWh: the request goes down; *Hot at* 07:00 and 18:00: half the day before 07:00.
    hass.states.async_set("sensor.boiler_kwh", "101.5", ENERGY)
    boilers = entry.runtime_data.boilers
    boilers._check()
    assert flexible.requests[ident].energy_kwh == 2.5
    # Why this plan: a note when the plan holds clearly less than is due (here: nothing placed).
    from custom_components.zephyr.core.flexible import FlexPlan

    short = boilers.short_notes({ident: FlexPlan(load=ident, need_kwh=2.5)})
    assert short == [
        {"code": "boiler_short", "load": ident, "name": "Boiler", "need_kwh": 2.5, "planned_kwh": 0.0, "until": "00:00", "power_w": 2000}
    ]
    assert boilers.short_notes({ident: FlexPlan(load=ident, need_kwh=2.5, quarters={dt_util.utcnow(): 2.4})}) == []
    # Not when it is asked but not planned yet (the next round plans it), nor when it is full.
    assert boilers.short_notes({}, requests=flexible.requests) == []
    boilers.full[ident] = boilers._key(ident)
    assert boilers.short_notes({}) == [] and boilers.short_notes({ident: FlexPlan(load=ident, need_kwh=2.5)}) == []
    boilers.full.pop(ident)
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"id": ident, "kind": "boiler_electric", "ready_at": ["07:00", "18:00"], "switch_by_zephyr": True},
    )
    assert reply["ok"]
    await hass.async_block_till_done()
    request = entry.runtime_data.flexible.requests[ident]
    assert dt_util.as_local(request.deadline).hour == 18  # 09:00 now: 07:00 is past, 18:00 next
    # The switch follows the plan's power for this quarter, only on a change.
    flexible = entry.runtime_data.flexible
    boilers = entry.runtime_data.boilers
    flexible.power_now = lambda load, now=None: 2000.0  # type: ignore[method-assign]
    boilers._switched.clear()
    on, off = len(calls_on), len(calls_off)
    boilers._switch()
    boilers._switch()
    await hass.async_block_till_done()
    assert len(calls_on) == on + 1 and calls_on[-1].data["entity_id"] == "switch.boiler"
    hass.states.async_set("switch.boiler", "on")
    flexible.power_now = lambda load, now=None: 0.0  # type: ignore[method-assign]
    boilers._switch()
    boilers._switch()
    await hass.async_block_till_done()
    assert len(calls_off) == off + 1
    # Not planned any more: its request goes.
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": ident, "kind": "other", "plan_mode": "none"})
    assert reply["ok"]
    await hass.async_block_till_done()
    assert ident not in entry.runtime_data.flexible.requests


async def test_a_water_heater_that_takes_nothing_while_on_is_full_for_its_day(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """26-12: a tank that is full takes nothing; the rest was planned again later on its day.
    Switched on by ZEPHYR as planned and below 100 W for 15 minutes: done until its next day."""
    from pytest_homeassistant_custom_component.common import async_mock_service

    async_mock_service(hass, "homeassistant", "turn_on")
    async_mock_service(hass, "homeassistant", "turn_off")
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    hass.states.async_set("sensor.boiler_kwh", "100.0", ENERGY)
    hass.states.async_set("sensor.boiler_w", "0", POWER)
    hass.states.async_set("switch.boiler", "on")
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={
            "kind": "boiler_electric",
            "name": "Boiler",
            "entities": {"power": "sensor.boiler_w", "energy": "sensor.boiler_kwh", "switch": "switch.boiler"},
            "power_w": 1140,
            "kwh_per_day": 3.7,
            "interruptible": False,
            "switch_by_zephyr": True,
        },
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    ident = reply["id"]
    flexible, boilers = entry.runtime_data.flexible, entry.runtime_data.boilers
    assert ident in flexible.requests
    # Heating: not full.
    flexible.power_now = lambda load, now=None: 1140.0  # type: ignore[method-assign]
    hass.states.async_set("sensor.boiler_w", "1140", POWER)
    for _ in range(20):
        freezer.tick(timedelta(minutes=1))
        boilers._check()
    assert not boilers.full_today(ident) and ident in flexible.requests
    # The thermostat cuts out: on, as planned, but 0 W. After 15 minutes it is full.
    hass.states.async_set("sensor.boiler_w", "0", POWER)
    for _ in range(14):
        freezer.tick(timedelta(minutes=1))
        boilers._check()
    assert not boilers.full_today(ident)
    for _ in range(2):
        freezer.tick(timedelta(minutes=1))
        boilers._check()
    assert boilers.full_today(ident) and ident not in flexible.requests
    row = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["id"] == ident)
    assert row["full_today"] is True
    # Full on another day than the one going on: planned again (its next day starts at 07:00).
    flexible.power_now = lambda load, now=None: 0.0  # type: ignore[method-assign]
    boilers.full[ident] = "2000-01-01"
    boilers._check()
    assert not boilers.full_today(ident) and ident in flexible.requests


async def test_a_water_heater_learns_its_day_and_power(hass: HomeAssistant) -> None:
    from custom_components.zephyr.boiler import next_request
    from custom_components.zephyr.core.aircos import AircoConfig

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    heater = AircoConfig(id="b", name="Boiler", energy_entity="sensor.b", kind="boiler_heatpump", plan_mode="energy", ready_at=("07:00",))
    night = datetime(2026, 12, 12, 23, 0, tzinfo=tz)
    assert next_request(heater, 3.0, 0.0, 2000, night) == (
        3.0,
        dt_util.as_utc(datetime(2026, 12, 13, 7, 0, tzinfo=tz)),
    )  # its day runs 07:00 to 07:00: no run of its own before midnight
    early = datetime(2026, 12, 13, 1, 0, tzinfo=tz)
    assert next_request(heater, 3.0, 0.0, 2000, early) == (3.0, dt_util.as_utc(datetime(2026, 12, 13, 7, 0, tzinfo=tz)))
    assert next_request(heater, 3.0, 2.99, 2000, early) is None  # done for today


async def test_a_water_heater_that_may_not_be_interrupted_keeps_its_night_in_one_day(hass: HomeAssistant) -> None:
    """25-12: with the calendar day the cheap night was split at midnight into two runs. Without a
    *Hot at* time a heater that may not be interrupted has its day from 07:00 to 07:00; one that
    may be interrupted keeps midnight; with *Hot at* times the last one ends its day."""
    from custom_components.zephyr.boiler import day_key, next_request
    from custom_components.zephyr.core.aircos import AircoConfig

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    whole = AircoConfig(id="b", name="Boiler", energy_entity="sensor.b", kind="boiler_electric", plan_mode="energy", interruptible=False)
    evening, night = datetime(2026, 12, 25, 22, 0, tzinfo=tz), datetime(2026, 12, 26, 1, 0, tzinfo=tz)
    next_seven = dt_util.as_utc(datetime(2026, 12, 26, 7, 0, tzinfo=tz))
    assert day_key(whole, evening) == day_key(whole, night) == "2026-12-25"
    assert next_request(whole, 3.7, 0.0, 1140, evening) == (3.7, next_seven)
    assert next_request(whole, 3.7, 2.1, 1140, night) == (1.6, next_seven)  # the same day: one run around midnight
    assert day_key(whole, datetime(2026, 12, 26, 7, 30, tzinfo=tz)) == "2026-12-26"
    parts = AircoConfig(id="c", name="Boiler", energy_entity="sensor.c", kind="boiler_electric", plan_mode="energy")
    assert day_key(parts, night) == "2026-12-26"
    assert next_request(parts, 3.7, 0.0, 1140, evening)[1] == dt_util.as_utc(datetime(2026, 12, 26, 0, 0, tzinfo=tz))  # type: ignore[index]
    twice = AircoConfig(
        id="d", name="Boiler", energy_entity="sensor.d", kind="boiler_electric", plan_mode="energy", ready_at=("07:00", "18:00")
    )
    assert next_request(twice, 4.0, 0.0, 2000, evening) == (2.0, next_seven)  # its day from 18:00: half by 07:00
    assert next_request(twice, 4.0, 2.0, 2000, datetime(2026, 12, 26, 9, 0, tzinfo=tz)) == (
        2.0,
        dt_util.as_utc(datetime(2026, 12, 26, 18, 0, tzinfo=tz)),
    )


async def test_the_large_consumers_move_into_the_list_with_their_ids(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """OPDRACHT-ui-verbruikers-een-lijst step 3 (migration): an installation with the list in the
    options (airco 1 by its loose counter, a consumer of ZEPHYR Control, an appliance) gets the
    large consumers as subentries with the same ids and settings; the old list stays."""
    from custom_components.zephyr.const import DOMAIN
    from custom_components.zephyr.consumer_store import MIGRATED, SUBENTRY_CONSUMER, consumer_subentries

    for entity in ("sensor.airco_kwh", "sensor.ev_kwh"):
        hass.states.async_set(entity, "5.0", ENERGY)
    hass.states.async_set("climate.airco", "heat", {"hvac_action": "heating"})
    hass.states.async_set(PLUG, "0", POWER)
    _set_prices(hass)
    entry = await _setup(hass, fake_sets, freezer, (9, 0), price_entity=PRICE)
    await _add(hass, entry, "Vaatwasser", "dishwasher", power_entity=PLUG, window_from="08:00:00", window_until="20:00:00")
    old_list = [
        {"id": "airco", "name": "Woonkamer", "energy_entity": "sensor.airco_kwh", "excluded_modes": ["heat"], "temperature": True},
        {
            "id": "laadpaal",
            "name": "Laadpaal",
            "kind": "ev",
            "energy_entity": "sensor.ev_kwh",
            "by": "zephyr_control",
            "sets_breaker": None,
        },
    ]
    # As an installation of before step 3: no mark, the list and airco 1's loose options.
    for sub in consumer_subentries(entry):
        hass.config_entries.async_remove_subentry(entry, sub.subentry_id)
    options = {k: v for k, v in entry.options.items() if k != MIGRATED}
    options.update({"excluded_aircos": old_list, "excluded_energy_entity": "sensor.airco_kwh", "excluded_climate_entity": "climate.airco"})
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.options[MIGRATED] is True and "excluded_aircos" not in entry.options  # the old list goes
    subs = {s.subentry_id: s for s in consumer_subentries(entry)}
    assert list(subs) == ["airco", "laadpaal"] and all(s.subentry_type == SUBENTRY_CONSUMER for s in subs.values())
    assert subs["airco"].data["climate_entity"] == "climate.airco" and subs["airco"].data["temperature"] is True
    assert subs["laadpaal"].data["by"] == "zephyr_control"
    control = entry.runtime_data.control
    assert [c.id for c in control.consumers] == ["airco", "laadpaal"]
    assert control.consumers[0].not_from_battery and control.consumers[0].excluded_modes == ("heat",)
    assert len(entry.runtime_data.appliances.appliances) == 1  # the appliance stays an appliance
    # Once only: a second start changes nothing.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert list(s.subentry_id for s in consumer_subentries(entry)) == ["airco", "laadpaal"]
    # Audit 5.6: airco 1's loose options went into the first consumer, not into the options.
    assert "excluded_energy_entity" not in entry.options and "consumers_loose_seen" not in entry.options
    assert consumer_subentries(entry)[0].data["energy_entity"] == "sensor.airco_kwh"


async def test_the_same_meter_twice_is_merged_into_one(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-ui-verbruikers-een-lijst §Migratie 4: an appliance and a large consumer on the same
    meter are marked ``duplicate``; *Merge* makes them one consumer per run with the large
    consumer's choices; both stay stored; removing it removes both."""
    from custom_components.zephyr.const import DOMAIN

    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    hass.states.async_set("sensor.vw_kwh", "2.0", ENERGY)
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={
            "kind": "other",
            "name": "Vaatwasser groot",
            "entities": {"power": PLUG, "energy": "sensor.vw_kwh"},
            "not_from_battery": True,
        },
    )
    assert reply["ok"], reply
    big = reply["id"]
    await hass.async_block_till_done()
    rows = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    washer = rows["Vaatwasser"]["id"]
    assert rows["Vaatwasser"]["duplicate"] == {"id": big, "name": "Vaatwasser groot"}
    assert rows["Vaatwasser groot"]["duplicate"] == {"id": washer, "name": "Vaatwasser"}
    assert rows["Laadpaal"]["duplicate"] is None
    reply = await _ws(client, type="zephyr/consumers/merge", appliance_id=washer, consumer_id=rows["Laadpaal"]["id"])
    assert reply == {"ok": False, "errors": {"consumer_id": "not_duplicate"}}
    reply = await _ws(client, type="zephyr/consumers/merge", appliance_id=washer, consumer_id=big)
    assert reply == {"ok": True, "id": washer, "reload": True}
    await hass.async_block_till_done()
    rows = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert list(rows) == ["Vaatwasser", "Laadpaal"]
    row = rows["Vaatwasser"]
    assert row["merged_with"] == big and row["duplicate"] is None and row["plan_mode"] == "run"
    assert row["not_from_battery"] is True and row["entities"]["energy"] == "sensor.vw_kwh" and row["entities"]["power"] == PLUG
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert [c.id for c in entry.runtime_data.control.consumers if c.id == big]  # still counted once, as before
    # Its choices go to the large consumer.
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "dishwasher", "not_from_battery": False})
    assert reply["ok"], reply
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert next(c for c in entry.runtime_data.control.consumers if c.id == big).not_from_battery is False
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "heat_pump"})
    assert reply == {"ok": False, "errors": {"plan_mode": "merged"}}
    reply = await _ws(client, type="zephyr/consumers/merge", appliance_id=washer, consumer_id=big)
    assert reply["errors"] == {"consumer_id": "merged"}
    await client.send_json_auto_id({"type": "zephyr/consumers/remove", "consumer_id": washer})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    left = [c["name"] for c in (await _ws(client, type="zephyr/consumers"))["consumers"]]
    assert left == ["Laadpaal"]


async def test_two_large_consumers_on_one_device_count_once(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-verbruikers-dubbel-herkennen: register_load with another counter but the same power
    meter gives the user's consumer; a pair that is already there is marked ``duplicate``, counted
    once (the user's own one), and the one of Control can go with ``force`` while Control is not loaded."""
    from custom_components.zephyr.const import DOMAIN
    from custom_components.zephyr.consumer_store import consumer_subentries

    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    for entity, attrs, value in (("sensor.hp_kwh", ENERGY, "10"), ("sensor.hp_cycle", ENERGY, "0.2"), ("sensor.hp_w", POWER, "0")):
        hass.states.async_set(entity, value, attrs)
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"kind": "heat_pump", "name": "Warmtepomp", "entities": {"energy": "sensor.hp_kwh", "power": "sensor.hp_w"}},
    )
    assert reply["ok"], reply
    own = reply["id"]
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    answer = await hass.services.async_call(
        DOMAIN,
        "register_load",
        {"load": "hp", "kind": "heat_pump", "energy_entity": "sensor.hp_cycle", "power_entity": "sensor.hp_w"},
        blocking=True,
        return_response=True,
    )
    assert answer["known"] and answer["load"] == own and not answer["changed"]  # §1: nothing added
    # A pair from before this check: a second consumer on the same power meter, by Control.
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"kind": "heat_pump", "name": "WP (Control)", "entities": {"energy": "sensor.hp_cycle", "power": "sensor.hp_w"}},
    )
    assert reply["ok"], reply
    double = reply["id"]
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    sub = next(s for s in consumer_subentries(entry) if s.subentry_id == double)
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, "by": "zephyr_control"})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    rows = {c["id"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert rows[own]["duplicate"] == {"id": double, "name": "WP (Control)"} and rows[own]["counted"]
    assert rows[double]["duplicate"] == {"id": own, "name": "Warmtepomp"} and rows[double]["counted"] is False
    assert rows[double]["control_gone"] is True and rows[own]["control_gone"] is False
    counted = [c.id for c in entry.runtime_data.control.consumers]
    assert own in counted and double not in counted  # §2: counted once
    await client.send_json_auto_id({"type": "zephyr/consumers/remove", "consumer_id": double})
    reply = await client.receive_json()
    assert not reply["success"] and reply["error"]["code"] == "owned_by_control"
    await client.send_json_auto_id({"type": "zephyr/consumers/remove", "consumer_id": double, "force": True})
    assert (await client.receive_json())["result"]["ok"]  # §3: Control is not loaded
    await hass.async_block_till_done()
    rows = {c["id"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert double not in rows and rows[own]["duplicate"] is None


async def test_other_integrations_can_list_the_large_consumers(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-zephyr-api-consumers-list: ``zephyr.get_consumers`` (feature ``list_consumers``)
    gives every large consumer with its meters, device and whether ``register_load`` made it."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.zephyr.const import DOMAIN

    _client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    api = await hass.services.async_call(DOMAIN, "get_api", {}, blocking=True, return_response=True)
    assert "list_consumers" in api["features"]
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("test", "charger")})
    registered = er.async_get(hass).async_get_or_create("sensor", "test", "wall_kwh", suggested_object_id="wall_kwh", device_id=device.id)
    assert registered.entity_id == "sensor.wall_kwh"
    hass.states.async_set("sensor.wall_kwh", "1.0", ENERGY)
    answer = await hass.services.async_call(
        DOMAIN, "register_load", {"load": "wall", "kind": "other", "energy_entity": "sensor.wall_kwh"}, blocking=True, return_response=True
    )
    assert answer["changed"]
    await hass.async_block_till_done()
    result = await hass.services.async_call(DOMAIN, "get_consumers", {}, blocking=True, return_response=True)
    rows = {c["id"]: c for c in result["consumers"]}
    assert "wall" in rows
    charger = next(c for c in rows.values() if c["name"] == "Laadpaal")
    assert charger == {
        "id": charger["id"],
        "name": "Laadpaal",
        "kind": "ev",
        "energy_entity": "sensor.ev_kwh",
        "power_entity": None,
        "extra_energy": [],
        "extra_power": [],
        "climate_entity": None,
        "device_id": None,
        "registered": False,
        "not_from_battery": True,
        "has_power": False,
    }
    assert rows["wall"]["registered"] is True and rows["wall"]["device_id"] == device.id
    assert all(c["kind"] != "dishwasher" for c in rows.values())  # appliances are not listed


async def test_the_order_of_the_list_is_kept_without_a_reload(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-verbruikers-volgorde-opslaan: the order of the groups and the consumers in them is
    stored as sent, given back in ``order``, and saving it does not reload ZEPHYR."""
    from unittest.mock import patch

    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    assert (await _ws(client, type="zephyr/consumers"))["order"] == {"groups": [], "items": {}}
    order = {"groups": ["climate", "white", "ev"], "items": {"ev": ["laadpaal", "x"], "white": []}}
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        assert await _ws(client, type="zephyr/consumers/order", **order) == {"ok": True}
        await hass.async_block_till_done()
    reload.assert_not_called()
    assert (await _ws(client, type="zephyr/consumers"))["order"] == order
    house = entry.runtime_data.house
    await house._save()
    stored = await house._store.async_load()
    assert stored["consumer_order"] == order
    await client.send_json_auto_id({"type": "zephyr/consumers/order", "groups": "climate", "items": {}})
    assert (await client.receive_json())["success"] is False  # not a list
    await client.send_json_auto_id({"type": "zephyr/consumers/order", "groups": [], "items": ["ev"]})
    assert (await client.receive_json())["success"] is False  # not a dict


async def test_an_appliance_keeps_its_energy_sensor(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-verbruikers-apparaat-energiesensor-en-opslaan §1: the energy sensor of an appliance
    is shown in the list and kept (and cleared) when it is saved."""
    from custom_components.zephyr.const import DOMAIN

    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    hass.states.async_set("sensor.washer_kwh", "12.0", ENERGY)
    rows = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    washer = rows["Vaatwasser"]["id"]
    assert rows["Vaatwasser"]["entities"]["energy"] is None
    sub = entry.subentries[washer]
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, "energy_entity": "sensor.washer_kwh"})
    await hass.async_block_till_done()
    rows = {c["id"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert rows[washer]["entities"]["energy"] == "sensor.washer_kwh"  # as made in HA
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "dishwasher", "entities": {"energy": None}})
    assert reply["ok"], reply
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert "energy_entity" not in entry.subentries[washer].data
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "dishwasher", "entities": {"energy": "sensor.washer_kwh"}}
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.subentries[washer].data["energy_entity"] == "sensor.washer_kwh"
    assert entry.runtime_data.appliances.appliances[washer].energy_entity == "sensor.washer_kwh"


async def test_the_old_consumer_copy_goes_after_the_move(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """An installation moved earlier still has the copy of the old list: the next start drops it, the consumers stay."""
    from custom_components.zephyr.const import DOMAIN
    from custom_components.zephyr.consumer_store import MIGRATED, consumer_subentries

    entry = await _setup(hass, fake_sets, freezer, (9, 0), price_entity=PRICE)
    assert entry.options.get(MIGRATED) is True
    before = [s.subentry_id for s in consumer_subentries(entry)]
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "excluded_aircos": [{"id": "oud", "energy_entity": "sensor.oud"}]}
    )
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert "excluded_aircos" not in entry.options
    assert [s.subentry_id for s in consumer_subentries(entry)] == before


async def test_an_appliance_on_the_sets_breaker_is_kept_and_counted(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-verbruiker-automaat-sets-opslaan-en-meer-fasen §2-3: *on the sets' breaker* of an
    appliance is saved, read back and counted off the sets' room; two phases share the power."""
    import pytest

    from custom_components.zephyr.const import DOMAIN

    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    rows = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    washer = rows["Vaatwasser"]["id"]
    assert rows["Vaatwasser"]["sets_breaker"] is None
    hass.states.async_set("sensor.washer_w", "2000", {"device_class": "power", "unit_of_measurement": "W"})
    entities = {"power": "sensor.washer_w"}
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "dishwasher", "entities": entities, "sets_breaker": "L2"}
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    rows = {c["id"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert rows[washer]["sets_breaker"] == "L2"  # read back, not empty
    assert await _ws(client, type="zephyr/settings/set", changes={"group_fuse": 16, "fuse_margin": 90})
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    control = entry.runtime_data.control
    assert control._read_shared_breaker() == pytest.approx({"L2": 2000})
    # Two phases of a 3-phase group: half on each.
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "dishwasher", "sets_breaker": ["L1", "L3"]})
    assert reply["ok"], reply
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.subentries[washer].data["sets_breaker"] == ["L1", "L3"]
    assert entry.runtime_data.control._read_shared_breaker() == pytest.approx({"L1": 1000, "L3": 1000})
    rows = {c["id"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert rows[washer]["sets_breaker"] == ["L1", "L3"]
    # Cleared.
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "dishwasher", "sets_breaker": None})
    assert reply["ok"], reply
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert "sets_breaker" not in entry.subentries[washer].data


async def test_the_place_is_stored_for_appliances_and_large_consumers(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-verbruiker-plaats-niet-opgeslagen-en-kelder: one source for the place, *Kelder* included."""
    from custom_components.zephyr.ws_views import stroom_view

    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)

    async def places() -> tuple[dict[str, str], dict[str, str]]:
        await hass.async_block_till_done()
        current = hass.config_entries.async_get_entry(entry.entry_id)
        listed = {c["name"]: c["floor"] for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
        drawn = {d["name"]: d["floor"] for d in stroom_view(current)["devices"] if d.get("name")}
        return listed, drawn

    # A new washer in the shed, then in the basement, then the default (the attic).
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"name": "Wasmachine", "kind": "washer", "entities": {"power": "sensor.lamp_w"}, "floor": "shed"},
    )
    assert reply["ok"], reply
    washer = reply["id"]
    listed, drawn = await places()
    assert listed["Wasmachine"] == "shed" and drawn["Wasmachine"] == "shed"
    for floor, shown in (("basement", "basement"), (None, "attic")):
        reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": washer, "kind": "washer", "floor": floor})
        assert reply["ok"], reply
        listed, drawn = await places()
        assert listed["Wasmachine"] == shown and drawn["Wasmachine"] == shown

    # A large consumer with an old value of the layout: the new choice wins, in the list and the picture.
    ev = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["name"] == "Laadpaal")
    house = hass.config_entries.async_get_entry(entry.entry_id).runtime_data.house
    house.floors[ev["id"]] = "first"
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": ev["id"], "kind": "ev", "floor": "basement"})
    assert reply["ok"], reply
    listed, drawn = await places()
    assert listed["Laadpaal"] == "basement" and drawn["Laadpaal"] == "basement"


async def test_a_consumer_with_a_sensor_gone_does_not_block_saving_another(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-verbruiker-opslaan-faalt-door-andere-verbruiker: one large consumer whose counter is
    gone from HA; another one moved → saved; the broken one is kept and shows what is missing."""
    client, _entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    gone = "sensor.dryer_kwh"
    hass.states.async_set(gone, "12.5", {"unit_of_measurement": "kWh", "device_class": "energy"})
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"name": "Ontvochtiger", "kind": "other", "entities": {"energy": gone}}
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    rows = [c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["store"] == "consumer"]
    ev = next(c for c in rows if c["name"] == "Laadpaal")
    broken = next(c for c in rows if c["name"] == "Ontvochtiger")
    hass.states.async_remove(gone)
    reply = await _ws(client, type="zephyr/consumers/update", consumer={"id": ev["id"], "kind": "ev", "floor": "basement"})
    assert reply["ok"], reply
    await hass.async_block_till_done()
    rows = {c["id"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}
    assert rows[broken["id"]]["entities"]["energy"] == gone and "energy" in rows[broken["id"]]["missing_entities"]
    assert rows[ev["id"]]["missing_entities"] == []
    # A sensor that does not exist, chosen just now, still fails — on its own field.
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": ev["id"], "kind": "ev", "entities": {"energy": "sensor.nope"}}
    )
    assert not reply["ok"] and reply["errors"] == {"entities.energy": "not_found"}


async def test_the_weather_choice_lives_in_the_consumers_list(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """Audit 5.3: the weather forecast is chosen in the consumers list; the old list is gone."""
    hass.states.async_set("weather.home", "sunny")
    hass.states.async_set("weather.other", "cloudy")
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    view = await _ws(client, type="zephyr/consumers")
    assert view["weather"] == {"chosen": None, "used": "weather.home"}
    # Only a weather entity that exists.
    assert await _ws(client, type="zephyr/consumers/weather", weather_entity="sensor.ev_kwh") == {
        "ok": False,
        "errors": {"weather_entity": "not_weather"},
    }
    reply = await _ws(client, type="zephyr/consumers/weather", weather_entity="weather.other")
    assert reply == {"ok": True, "changed": True, "reload": True}
    await hass.async_block_till_done()
    entry = hass.config_entries.async_get_entry(entry.entry_id)
    assert entry.options["weather_entity"] == "weather.other"
    assert (await _ws(client, type="zephyr/consumers"))["weather"] == {"chosen": "weather.other", "used": "weather.other"}
    # Back to automatic.
    assert (await _ws(client, type="zephyr/consumers/weather", weather_entity=None))["changed"] is True
    await hass.async_block_till_done()
    assert "weather_entity" not in hass.config_entries.async_get_entry(entry.entry_id).options
    # ZEPHYR itself no longer registers the old list's command (this file adds its own for tests).
    from custom_components.zephyr import websocket_api as zephyr_ws

    assert "ws_aircos_update" not in dir(zephyr_ws)


async def _plan(hass: HomeAssistant, name: str, **data: Any) -> Any:
    reply = await hass.services.async_call("zephyr", "plan_appliance", {"appliance": name, **data}, blocking=True, return_response=True)
    await hass.async_block_till_done()
    return reply


async def test_start_at_is_a_fixed_start_also_with_a_window_from_the_caller(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-zephyr-api-plan-snelheid §2: *Starten om 15:00* plans exactly 15:00, also when a
    caller (Control) sends its own ``start_after``/``done_before``."""
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    dish = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["name"] == "Vaatwasser")
    await _ws(
        client, type="zephyr/consumers/update", consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "start", "time": "15:00"}
    )
    await hass.async_block_till_done()
    now = dt_util.now()
    await _plan(hass, "Vaatwasser", start_after=now.isoformat(), done_before=(now + timedelta(hours=24)).isoformat())
    run = next(p for p in entry.runtime_data.appliances.planned if p.appliance == dish["id"])
    assert run.fixed_start is not None and dt_util.as_local(run.fixed_start).strftime("%H:%M") == "15:00"
    assert run.start == run.fixed_start


async def test_a_planned_run_follows_a_changed_when_setting(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """§2 (a): planned as *Zo goedkoop mogelijk*, then set to *Starten om 15:00*: the run goes at 15:00."""
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    dish = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["name"] == "Vaatwasser")
    await _ws(client, type="zephyr/consumers/update", consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "cheapest"})
    await hass.async_block_till_done()
    await _plan(hass, "Vaatwasser")
    manager = entry.runtime_data.appliances
    assert next(p for p in manager.planned if p.appliance == dish["id"]).fixed_start is None
    await _ws(
        client, type="zephyr/consumers/update", consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "start", "time": "15:00"}
    )
    await hass.async_block_till_done()
    manager = entry.runtime_data.appliances
    runs = [p for p in manager.planned if p.appliance == dish["id"]]
    assert len(runs) == 1 and runs[0].fixed_start is not None
    assert dt_util.as_local(runs[0].fixed_start).strftime("%H:%M") == "15:00"


async def test_not_before_holds_when_the_caller_sends_only_done_before(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """§3: *Klaar om 15:00, niet vóór 08:00* with Control's ``done_before``: no start before 08:00."""
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    dish = next(c for c in (await _ws(client, type="zephyr/consumers"))["consumers"] if c["name"] == "Vaatwasser")
    await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"id": dish["id"], "kind": "dishwasher", "time_mode": "ready", "time": "15:00", "time_from": "08:00"},
    )
    await hass.async_block_till_done()
    # Control's own goal: tomorrow 15:00. Without *Niet vóór* the window would run through the night.
    tomorrow = dt_util.now().replace(hour=15, minute=0, second=0, microsecond=0) + timedelta(days=1)
    await _plan(hass, "Vaatwasser", done_before=tomorrow.isoformat())
    run = next(p for p in entry.runtime_data.appliances.planned if p.appliance == dish["id"])
    assert dt_util.as_local(run.window_start) == tomorrow.replace(hour=8)
    assert run.start is not None and run.start >= run.window_start


async def test_an_appliance_without_a_power_sensor_is_planned_per_run(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """IDEE-apparaat-zonder-vermogenssensor: a dishwasher behind Home Connect, without a plug. It was
    refused (``needs_meter``); now it is planned per run with the kWh and duration filled in, the
    run counts half on top of the house profile, and other integrations see it as filled."""
    client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    reply = await _ws(
        client,
        type="zephyr/consumers/update",
        consumer={"name": "Bosch", "kind": "dishwasher", "plan_mode": "run", "time_mode": "cheapest", "run_kwh": 0.9, "run_minutes": 180},
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    row = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}["Bosch"]
    assert row["store"] == "appliance" and row["plan_mode"] == "run" and row["entities"]["power"] is None
    assert row["run_kwh"] == 0.9 and row["run_minutes"] == 180
    assert row["profile"] == {"kwh": 0.9, "minutes": 180, "source": "filled"}
    manager = entry.runtime_data.appliances
    bosch = manager.by_name("Bosch")
    assert manager.planning_profiles()[bosch.id] == pytest.approx([w * 0.5 for w in bosch.profile()])
    # Planned like any appliance; other integrations see it without a plug, with the filled profile.
    response = await hass.services.async_call("zephyr", "plan_appliance", {"appliance": "Bosch"}, blocking=True, return_response=True)
    assert response is not None and manager.planned and manager.planned[-1].appliance == bosch.id
    listed = await hass.services.async_call("zephyr", "get_appliances", {}, blocking=True, return_response=True)
    mine = next(a for a in listed["appliances"] if a["appliance_id"] == bosch.id)  # type: ignore[union-attr]
    assert mine["plug"] is False and mine["profile"] == {"kwh": 0.9, "minutes": 180, "source": "filled"}
    # Emptied: the kind's profile again.
    reply = await _ws(
        client, type="zephyr/consumers/update", consumer={"id": bosch.id, "kind": "dishwasher", "run_kwh": None, "run_minutes": None}
    )
    assert reply["ok"], reply
    await hass.async_block_till_done()
    row = {c["name"]: c for c in (await _ws(client, type="zephyr/consumers"))["consumers"]}["Bosch"]
    assert row["run_kwh"] is None and row["profile"]["source"] == "default" and row["profile"]["minutes"] == 150


async def test_another_integration_adds_an_appliance_without_a_meter(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """``zephyr.add_appliance`` (feature ``add_appliance``): ZEPHYR Control adds the dishwasher it
    drives; a second call with the same name returns it unchanged."""
    _client, entry = await _start(hass, fake_sets, freezer, hass_ws_client)
    data = {"name": "Bosch", "kind": "dishwasher", "run_kwh": 1.1, "run_minutes": 200}
    first = await hass.services.async_call("zephyr", "add_appliance", data, blocking=True, return_response=True)
    assert first is not None and first["created"] is True
    await hass.async_block_till_done()
    manager = entry.runtime_data.appliances
    bosch = manager.by_name("Bosch")
    assert bosch is not None and bosch.id == first["appliance_id"] and bosch.plan_mode == "run" and bosch.power_entity is None
    assert bosch.profile_source == "filled" and len(bosch.profile()) == 200
    again = await hass.services.async_call("zephyr", "add_appliance", {**data, "run_kwh": 2.0}, blocking=True, return_response=True)
    assert again == {"appliance_id": bosch.id, "created": False}
    assert entry.runtime_data.appliances.by_name("Bosch").run_kwh == 1.1
    # An existing appliance (with a plug) is returned too, not doubled.
    same = await hass.services.async_call("zephyr", "add_appliance", {"name": "Vaatwasser"}, blocking=True, return_response=True)
    assert same is not None and same["created"] is False
