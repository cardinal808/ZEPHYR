"""Surplus solar at a negative export price (PLANNING 1.1/1.2)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.zephyr.curtail import planner_curtails
from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics
from custom_components.zephyr.websocket_api import events_view, now_snapshot

from .conftest import FakeSets
from .test_costs import P1, PRICE, _run
from .test_live import _switch
from .test_shadow import _install_with_p1

SWITCH = "switch.export_limiter"
NUMBER = "number.solaredge_active_power_limit"


EXPORT_SWITCH = [{"id": "inverter_1", "kind": "export_limit", "entity": SWITCH}]
LIMIT_5K = [{"id": "inverter_1", "kind": "limit", "entity": NUMBER, "rated_w": 5000}]


async def _inverters(hass: HomeAssistant, entry: Any, items: list[dict[str, Any]], **options: Any) -> None:
    hass.config_entries.async_update_entry(entry, options={**entry.options, "curtail_inverters": items, **options})
    await hass.async_block_till_done()


def _prices(hass: HomeAssistant, value: float) -> None:
    start = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)
    raw = [{"start": start + timedelta(hours=h), "end": start + timedelta(hours=h + 1), "value": value} for h in range(24)]
    hass.states.async_set(PRICE, str(value), {"raw_today": raw, "raw_tomorrow": [], "unit": "kWh"})


def test_planner_counts_surplus_as_curtailed_only_when_something_curtails() -> None:
    assert not planner_curtails({})
    assert not planner_curtails({"curtail_negative": "curtail_off"})
    assert planner_curtails({"curtail_negative": "curtail_external"})
    assert not planner_curtails({"curtail_negative": "curtail_zephyr"})  # only the sets' own panels
    assert planner_curtails({"curtail_negative": "curtail_zephyr", "curtail_inverters": EXPORT_SWITCH})
    assert planner_curtails({"curtail_negative": "curtail_zephyr", "curtail_inverters": LIMIT_5K})
    # A limit without a rated power cannot regulate.
    assert not planner_curtails({"curtail_negative": "curtail_zephyr", "curtail_inverters": [{"kind": "limit", "entity": NUMBER}]})
    # VERZOEK-zephyr-kern-0.16-opties §5: Frank switches the inverter off at a negative price.
    frank = {"tariff_supplier": "frank_energie", "tariff_options": ["slim_terugleveren"]}
    assert planner_curtails(frank)
    assert planner_curtails({**frank, "tariff_supplier": "frank_energie_kwartier"})
    assert not planner_curtails({**frank, "tariff_supplier": "tibber"})  # the option is Frank's
    assert not planner_curtails({"tariff_supplier": "frank_energie"})


async def test_zephyr_blocks_export_and_turns_the_switch_on(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    calls: list[tuple[str, str]] = []

    async def record(call: ServiceCall) -> None:
        calls.append((call.service, call.data["entity_id"]))
        hass.states.async_set(SWITCH, "on" if call.service == "turn_on" else "off")

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    _prices(hass, -0.50)  # even with saldering below zero
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"p1_entity": P1, "price_entity": PRICE, "curtail_negative": "curtail_zephyr"}
    )
    await hass.async_block_till_done()
    await _inverters(hass, entry, EXPORT_SWITCH)
    await _run(hass, freezer, 10)  # P1 reporting
    await _switch(hass, True)  # live: ZEPHYR may write
    # Then a fake inverter switch (the switch services of HA would otherwise handle it).
    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    hass.states.async_set(SWITCH, "off")
    await _run(hass, freezer, 30)
    curtail = entry.runtime_data.curtail
    assert curtail.negative and curtail.export_blocked is True and curtail.sell is not None and curtail.sell < 0
    assert ("turn_on", SWITCH) in calls, (curtail.inverters, curtail.last_error)
    await _run(hass, freezer, 20)
    assert any(props.get("gridReverse") == 2 for _, props in fake_sets.writes), fake_sets.writes

    # The next quarter has a positive price again: switch off, export allowed.
    _prices(hass, 0.10)
    freezer.move_to(datetime(2026, 11, 25, 12, 15, 4, tzinfo=dt_util.get_default_time_zone()))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await _run(hass, freezer, 10)
    assert not curtail.negative and curtail.export_blocked is False
    assert calls[-1] == ("turn_off", SWITCH)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["curtail"]["mode"] == "curtail_zephyr" and diag["curtail"]["inverters"][0]["kind"] == "export_limit"


async def test_zephyr_limits_the_inverter_power(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    values: list[float] = []

    async def set_value(call: ServiceCall) -> None:
        values.append(call.data["value"])
        hass.states.async_set(NUMBER, str(call.data["value"]))

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    hass.states.async_set("sensor.inverter_power", "3000", {"unit_of_measurement": "W"})
    _prices(hass, -0.50)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "p1_entity": P1,
            "price_entity": PRICE,
            "solar_power_entities": ["sensor.inverter_power"],
            "curtail_negative": "curtail_zephyr",
            "curtail_in_shadow": True,  # shadow mode, but asked to curtail anyway
        },
    )
    await hass.async_block_till_done()
    await _inverters(hass, entry, LIMIT_5K)
    hass.services.async_register("number", "set_value", set_value)
    hass.states.async_set(NUMBER, "100")
    await _run(hass, freezer, 30, watts=-1000.0)
    assert entry.runtime_data.curtail.negative
    room = entry.runtime_data.curtail._charge_room()
    assert room > 0  # the set is not full: it may still charge from the surplus
    assert values and values[-1] == round((3000 + room - 1000 - 50) / 5000 * 100)
    assert planner_curtails(dict(entry.options))
    now = now_snapshot(hass, entry)["curtail"]
    assert now["active"] and now["negative"] and now["export_blocked"] and now["percent"] == values[-1] and now["switch_on"] is None
    events = events_view(entry)
    assert [p["day"] for p in events["peaks"]] == ["2026-11-25"] and set(events["peaks"][0]) == {"day", "kwh", "holds"}
    _prices(hass, 0.10)
    freezer.move_to(datetime(2026, 11, 25, 12, 15, 4, tzinfo=dt_util.get_default_time_zone()))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await _run(hass, freezer, 20, watts=-1000.0)
    assert values[-1] == 100
    now = now_snapshot(hass, entry)["curtail"]
    assert not now["active"] and now["percent"] is None and now["mode"] == "curtail_zephyr"
    # Let go after the own limit is undone: another system's limit stays (scan #2).
    count = len(values)
    hass.states.async_set(NUMBER, "60")
    await _run(hass, freezer, 30, watts=-1000.0)
    assert len(values) == count


async def test_shadow_mode_writes_nothing_to_the_inverter(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    # Scan #2: shadow mode promises no writes; ZEPHYR only shows what it would do.
    values: list[float] = []

    async def set_value(call: ServiceCall) -> None:
        values.append(call.data["value"])

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    hass.states.async_set("sensor.inverter_power", "3000", {"unit_of_measurement": "W"})
    _prices(hass, 0.10)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "p1_entity": P1,
            "price_entity": PRICE,
            "solar_power_entities": ["sensor.inverter_power"],
            "curtail_negative": "curtail_zephyr",
        },
    )
    await hass.async_block_till_done()
    await _inverters(hass, entry, LIMIT_5K)
    hass.services.async_register("number", "set_value", set_value)
    hass.states.async_set(NUMBER, "60")  # another system limits the inverter
    await _run(hass, freezer, 30, watts=-1000.0)
    assert values == []  # not back to 100 % every 10 s
    _prices(hass, -0.50)
    freezer.move_to(datetime(2026, 11, 25, 12, 15, 4, tzinfo=dt_util.get_default_time_zone()))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await _run(hass, freezer, 30, watts=-1000.0)
    curtail = entry.runtime_data.curtail
    assert curtail.negative and values == []
    now = now_snapshot(hass, entry)["curtail"]
    assert now["writing"] is False and now["wanted"] is not None and now["percent"] is None


async def test_switch_follows_only_a_turn_of_the_price(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    calls: list[str] = []

    async def record(call: ServiceCall) -> None:
        calls.append(call.service)
        hass.states.async_set(SWITCH, "on" if call.service == "turn_on" else "off")

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    _prices(hass, -0.50)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"p1_entity": P1, "price_entity": PRICE, "curtail_negative": "curtail_zephyr"}
    )
    await hass.async_block_till_done()
    await _inverters(hass, entry, EXPORT_SWITCH)
    await _run(hass, freezer, 10)
    await _switch(hass, True)
    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    hass.states.async_set(SWITCH, "off")
    await _run(hass, freezer, 30)
    assert calls == ["turn_on"]
    hass.states.async_set(SWITCH, "off")  # the user turns it off by hand
    freezer.move_to(datetime(2026, 11, 25, 12, 15, 4, tzinfo=dt_util.get_default_time_zone()))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await _run(hass, freezer, 10)
    assert calls == ["turn_on"]  # still negative: not turned on again


async def test_own_switch_is_turned_off_after_going_back_to_shadow(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    calls: list[str] = []

    async def record(call: ServiceCall) -> None:
        calls.append(call.service)
        hass.states.async_set(SWITCH, "on" if call.service == "turn_on" else "off")

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    _prices(hass, -0.50)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"p1_entity": P1, "price_entity": PRICE, "curtail_negative": "curtail_zephyr"}
    )
    await hass.async_block_till_done()
    await _inverters(hass, entry, EXPORT_SWITCH)
    await _run(hass, freezer, 10)
    await _switch(hass, True)
    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    hass.states.async_set(SWITCH, "off")
    await _run(hass, freezer, 30)
    await _switch(hass, False)  # shadow mode
    _prices(hass, 0.10)
    freezer.move_to(datetime(2026, 11, 25, 12, 15, 4, tzinfo=dt_util.get_default_time_zone()))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await _run(hass, freezer, 10)
    assert calls == ["turn_on", "turn_off"]  # its own switch is undone, then nothing more
    assert entry.runtime_data.curtail.export_blocked is False


async def test_the_old_inverter_settings_become_the_list(hass: HomeAssistant) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.zephyr import async_migrate_entry
    from custom_components.zephyr.const import DOMAIN

    options = {"curtail_negative": "curtail_zephyr", "curtail_number": NUMBER, "curtail_inverter_w": 5000, "curtail_switch": SWITCH}
    entry = MockConfigEntry(domain=DOMAIN, version=1, minor_version=6, options=options)
    entry.add_to_hass(hass)
    assert await async_migrate_entry(hass, entry)
    assert entry.minor_version == 10
    assert "curtail_number" not in entry.options and "curtail_switch" not in entry.options and "curtail_inverter_w" not in entry.options
    assert entry.options["curtail_inverters"] == [
        {"id": "inverter_1", "name": "", "kind": "limit", "entity": NUMBER, "rated_w": 5000.0},
        {"id": "inverter_2", "name": "", "kind": "export_limit", "entity": SWITCH, "rated_w": None},
    ]


async def test_the_largest_limits_and_the_smallest_goes_off(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """A 3 kW limit inverter and a 2 kW one on a switch: the limit first, then the switch off, all back at a positive price."""
    small = "switch.shed_inverter"
    values: list[float] = []
    calls: list[str] = []

    async def set_value(call: ServiceCall) -> None:
        values.append(call.data["value"])
        hass.states.async_set(NUMBER, str(call.data["value"]))

    async def record(call: ServiceCall) -> None:
        calls.append(call.service)
        hass.states.async_set(small, "on" if call.service == "turn_on" else "off")

    client = await hass_ws_client(hass)
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    hass.states.async_set("sensor.inverter_power", "4000", {"unit_of_measurement": "W"})
    hass.states.async_set(NUMBER, "100")
    hass.states.async_set(small, "on")
    _prices(hass, -0.50)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "p1_entity": P1,
            "price_entity": PRICE,
            "solar_power_entities": ["sensor.inverter_power"],
            "curtail_negative": "curtail_zephyr",
            "curtail_in_shadow": True,
            "curtail_switch_off": True,
        },
    )
    await hass.async_block_till_done()
    await client.send_json_auto_id(
        {
            "type": "zephyr/curtail/inverters/update",
            "inverters": [
                {"name": "Schuur", "kind": "switch", "entity": small, "rated_w": 2000},
                {"name": "Dak", "kind": "limit", "entity": NUMBER, "rated_w": 3000},
            ],
        }
    )
    reply = (await client.receive_json())["result"]
    assert reply["ok"] and reply["inverters"] == ["inverter_1", "inverter_2"]
    await hass.async_block_till_done()
    hass.services.async_register("number", "set_value", set_value)
    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    curtail = entry.runtime_data.curtail
    curtail._charge_room = lambda: 0.0  # type: ignore[method-assign]  # full sets: no room to charge
    assert curtail.regulator is not None and curtail.regulator.entity == NUMBER
    # 800 W export: the limit takes it, the switch stays on.
    await _run(hass, freezer, 40, watts=-800.0)
    assert values and values[-1] < 100 and calls == []
    # 4 kW export: the limit goes to 0 %, and after a minute the small one off.
    await _run(hass, freezer, 120, watts=-4000.0)
    assert values[-1] == 0 and calls == ["turn_off"]
    now = now_snapshot(hass, entry)["curtail"]
    by_name = {i["name"]: i for i in now["inverters"]}
    assert by_name["Schuur"]["off"] and by_name["Schuur"]["curtailed"] and by_name["Dak"]["role"] == "regulator"
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert all(i["entity"] is None for i in diag["curtail"]["inverters"]) and diag["curtail"]["off"] == ["inverter_1"]
    # A positive price: all back.
    _prices(hass, 0.10)
    freezer.move_to(datetime(2026, 11, 25, 12, 15, 4, tzinfo=dt_util.get_default_time_zone()))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await _run(hass, freezer, 20, watts=0.0)
    assert values[-1] == 100 and calls[-1] == "turn_on" and not curtail.shedder.off


async def test_after_a_restart_the_old_curtailing_is_undone_once(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """Review #429: a restart during a negative price may leave an export limit on or a limit at 0 %;
    the next check outside it undoes that once (an inverter switched off is left alone)."""
    small, shed = "number.small_inverter", "switch.shed_inverter"
    calls: list[tuple[str, Any]] = []

    async def set_value(call: ServiceCall) -> None:
        calls.append(("set_value", call.data["entity_id"]))
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]))

    async def record(call: ServiceCall) -> None:
        calls.append((call.service, call.data["entity_id"]))

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    hass.states.async_set(NUMBER, "40")
    hass.states.async_set(small, "0")
    hass.states.async_set(SWITCH, "on")
    hass.states.async_set(shed, "off")
    _prices(hass, 0.10)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"p1_entity": P1, "price_entity": PRICE, "curtail_negative": "curtail_zephyr", "curtail_in_shadow": True}
    )
    await hass.async_block_till_done()
    await _inverters(
        hass,
        entry,
        [
            {"id": "a", "kind": "limit", "entity": NUMBER, "rated_w": 5000},
            {"id": "b", "kind": "limit", "entity": small, "rated_w": 1000},
            {"id": "c", "kind": "export_limit", "entity": SWITCH},
            {"id": "d", "kind": "switch", "entity": shed, "rated_w": 800},
        ],
    )
    hass.services.async_register("number", "set_value", set_value)
    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    await entry.runtime_data.curtail.async_check()
    await hass.async_block_till_done()
    assert ("turn_off", SWITCH) in calls and ("set_value", small) in calls
    assert hass.states.get(small).state == "100" and ("turn_on", shed) not in calls
    calls.clear()
    await entry.runtime_data.curtail.async_check()  # only once
    assert [c for c in calls if c[1] in (small, SWITCH)] == []


async def test_a_limit_with_its_own_switch_goes_off_and_on_by_the_switch(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """OPDRACHT-omvormer-begrenzing-plus-aan-uit: two inverters with a limit and a switch, each still
    190 W at 0 %. At a negative price first the small one off with its switch, then the regulator;
    kept over a restart; on again at a positive price."""
    from custom_components.zephyr.core.curtail_inverters import ESCALATE_S, MIN_SWITCH_S
    from custom_components.zephyr.curtail import CurtailManager

    small_n, big_sw, small_sw = "number.small_inverter", "switch.big_inverter", "switch.small_inverter"
    calls: list[tuple[str, str]] = []

    async def set_value(call: ServiceCall) -> None:
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]))

    async def record(call: ServiceCall) -> None:
        calls.append((call.service, call.data["entity_id"]))
        hass.states.async_set(call.data["entity_id"], "on" if call.service == "turn_on" else "off")

    client = await hass_ws_client(hass)
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 11, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    hass.states.async_set("sensor.inverter_power", "380", {"unit_of_measurement": "W"})
    for entity, state in ((NUMBER, "100"), (small_n, "100"), (big_sw, "on"), (small_sw, "on")):
        hass.states.async_set(entity, state)
    _prices(hass, -0.50)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "p1_entity": P1,
            "price_entity": PRICE,
            "solar_power_entities": ["sensor.inverter_power"],
            "curtail_negative": "curtail_zephyr",
            "curtail_in_shadow": True,
            "curtail_switch_off": True,
        },
    )
    await hass.async_block_till_done()
    items = [
        {"name": "Groot", "kind": "limit", "entity": NUMBER, "rated_w": 3000, "switch_entity": big_sw, "min_w": 190},
        {"name": "Klein", "kind": "limit", "entity": small_n, "rated_w": 1500, "switch_entity": "number.wrong"},
    ]
    await client.send_json_auto_id({"type": "zephyr/curtail/inverters/update", "inverters": items})
    reply = (await client.receive_json())["result"]
    assert not reply["ok"] and reply["errors"] == {"1.switch_entity": "not_switch"}
    items[1] |= {"switch_entity": small_sw, "min_w": 190}
    await client.send_json_auto_id({"type": "zephyr/curtail/inverters/update", "inverters": items})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    await client.send_json_auto_id({"type": "zephyr/settings/get"})
    read = (await client.receive_json())["result"]["curtail_inverters"]
    assert [(i["switch_entity"], i["min_w"]) for i in read] == [(big_sw, 190.0), (small_sw, 190.0)]
    hass.services.async_register("number", "set_value", set_value)
    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    curtail = entry.runtime_data.curtail
    curtail._charge_room = lambda: 0.0  # type: ignore[method-assign]
    # 380 W export with both at 0 %: the small one off, then the regulator.
    hass.states.async_set(NUMBER, "0")
    hass.states.async_set(small_n, "0")
    await _run(hass, freezer, int(ESCALATE_S) + 30, watts=-380.0)
    assert calls == [("turn_off", small_sw)]
    await _run(hass, freezer, int(MIN_SWITCH_S + ESCALATE_S) + 30, watts=-190.0)
    assert calls == [("turn_off", small_sw), ("turn_off", big_sw)]
    view = {i["name"]: i for i in now_snapshot(hass, entry)["curtail"]["inverters"]}
    assert view["Groot"]["off_by_zephyr"] and view["Klein"]["off_by_zephyr"] and view["Groot"]["has_switch"]
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert all(i["switch_entity"] is None and i["has_switch"] for i in diag["curtail"]["inverters"])
    # A restart (no unload): what ZEPHYR turned off is known again, and goes on at a positive price.
    await _run(hass, freezer, 5, watts=0.0)
    restarted = CurtailManager(hass, dict(entry.options), entry.runtime_data, entry.entry_id)
    await restarted._load_switched()
    assert set(restarted.switched_off) == {"inverter_1", "inverter_2"} and set(restarted.shedder.off) == set(restarted.switched_off)
    # The user turns a third, own switch off: not ZEPHYR's, so it is left alone.
    hass.states.async_set("switch.user_inverter", "off")
    _prices(hass, 0.10)
    await restarted.async_check()
    await hass.async_block_till_done()
    assert ("turn_on", big_sw) in calls and ("turn_on", small_sw) in calls and not restarted.switched_off
    assert hass.states.get("switch.user_inverter").state == "off"


async def test_an_inverter_gone_from_ha_does_not_block_saving_the_list(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """REVIEW-audit-consistentie A1: the limit of one inverter is gone from HA; the list can still
    be saved (another one added, or that one removed). A new entity that does not exist still fails."""
    client = await hass_ws_client(hass)
    await _install_with_p1(hass, fake_sets)
    hass.states.async_set(NUMBER, "100")
    hass.states.async_set("switch.small_inverter", "on")
    items = [{"name": "Groot", "kind": "limit", "entity": NUMBER, "rated_w": 3000}]
    await client.send_json_auto_id({"type": "zephyr/curtail/inverters/update", "inverters": items})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    hass.states.async_remove(NUMBER)
    items = [*items, {"name": "Klein", "kind": "switch", "entity": "switch.small_inverter"}]
    await client.send_json_auto_id({"type": "zephyr/curtail/inverters/update", "inverters": items})
    reply = (await client.receive_json())["result"]
    assert reply["ok"], reply
    await hass.async_block_till_done()
    items = [*items, {"name": "Nieuw", "kind": "switch", "entity": "switch.nope"}]
    await client.send_json_auto_id({"type": "zephyr/curtail/inverters/update", "inverters": items})
    reply = (await client.receive_json())["result"]
    assert reply == {"ok": False, "errors": {"2.entity": "not_found"}}


def test_the_threshold_counts_only_when_zephyr_can_curtail() -> None:
    """1-1-2027: *Curtail from export price* only with mode ZEPHYR and an inverter it can limit."""
    from custom_components.zephyr.curtail import curtail_below

    zephyr = {"curtail_negative": "curtail_zephyr", "curtail_inverters": LIMIT_5K, "curtail_below": 0.01}
    assert curtail_below(zephyr) == 0.01
    assert curtail_below({**zephyr, "curtail_negative": "curtail_external"}) == 0.0
    assert curtail_below({**zephyr, "curtail_inverters": []}) == 0.0
    assert curtail_below({**zephyr, "curtail_below": None}) == 0.0


async def test_below_the_threshold_export_is_blocked_at_a_positive_price(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """A user with a fixed compensation of 0.25 ct: curtail from € 0.01, also at a positive price; the
    planner counts the curtailed surplus as worth nothing there."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2027, 3, 25, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    _prices(hass, 0.10)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"p1_entity": P1, "price_entity": PRICE, "curtail_negative": "curtail_zephyr"}
    )
    await hass.async_block_till_done()
    await _inverters(hass, entry, EXPORT_SWITCH)
    await _run(hass, freezer, 30)
    curtail = entry.runtime_data.curtail
    assert curtail.sell is not None and 0 < curtail.sell < 0.5 and not curtail.negative
    await _inverters(hass, entry, EXPORT_SWITCH, curtail_below=0.5)
    await _run(hass, freezer, 30)
    curtail = entry.runtime_data.curtail
    assert curtail.below == 0.5 and curtail.negative and curtail.export_blocked is True
    assert entry.runtime_data.planner.settings.curtail_below == 0.5
