"""B41 (SPEC-airco) in Home Assistant: the air conditioner is not fed from the battery while heating."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.zephyr.consumer_store import consumer_items
from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics

from .conftest import FakeSets
from .test_shadow import P1, _install_with_p1, _p1

pytestmark = pytest.mark.usefixtures("aircos_list_save")  # audit 5.3: see list_save

ENERGY = "sensor.airco_energy"
CLIMATE = "climate.airco"


def _energy(hass: HomeAssistant, kwh: float) -> None:
    hass.states.async_set(ENERGY, str(kwh), {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"})


async def _loose(hass: HomeAssistant, entry: Any, **loose: Any) -> None:
    """Airco 1's loose options as an older installation still has them (the HA options window no
    longer shows them, REVIEW-airco-als-verzamelnaam B)."""
    hass.config_entries.async_update_entry(entry, options={**entry.options, **loose})
    await hass.async_block_till_done()


def _climate(hass: HomeAssistant, mode: str, action: str) -> None:
    hass.states.async_set(CLIMATE, mode, {"hvac_action": action})


async def test_airco_heating_is_not_fed_from_the_battery(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    entry = await _install_with_p1(hass, fake_sets)
    await _loose(hass, entry, excluded_energy_entity=ENERGY, excluded_climate_entity=CLIMATE)
    await hass.async_block_till_done()
    control = entry.runtime_data.control
    assert control.excluded is not None and control.excluded.active()

    # +0.25 kWh after 500 s: ~1.8 kW.
    freezer.tick(timedelta(seconds=500))
    _energy(hass, 115.25)
    await hass.async_block_till_done()
    assert round(control.excluded.power(time.monotonic())) == 1800

    # P1 2 000 W while the set delivers 760 W: the house wants 2 760 W, of which 1 800 W is the airco.
    for _ in range(20):
        await _p1(hass, freezer, 2000)
    assert round(control.engine.excluded_now) == 1800
    diag = await async_get_config_entry_diagnostics(hass, entry)
    excluded = diag["control"]["excluded_load"]
    assert excluded["active"] and excluded["power_w"] == 1800 and excluded["blocked_modes"] == ["heat"]
    assert any(d.get("excluded") == 1800 for d in diag["control"]["decisions"])

    # Cost log: the quarter gets the air conditioner's kWh counted while it was excluded.
    costs = entry.runtime_data.costs
    assert costs is not None
    boundary = dt_util.now().replace(second=0, microsecond=0)
    await costs.async_close(boundary)  # first close: reference
    _energy(hass, 115.5)
    freezer.tick(timedelta(seconds=500))
    await hass.async_block_till_done()
    record = await costs.async_close(boundary + timedelta(minutes=15))
    assert record is not None and record["excluded_kwh"] == 0.25

    # The airco stops: held while the P1 still shows it (OPDRACHT-niet-uit-accu-sync-met-p1),
    # at most 60 s; then nothing is excluded any more.
    _climate(hass, "heat", "idle")
    await _p1(hass, freezer, 2000)
    assert control.engine.excluded_now > 0
    for _ in range(7):
        await _p1(hass, freezer, 2000, seconds=10)
    assert control.engine.excluded_now == 0

    # Cooling may come from the battery (default: only heating is blocked).
    _climate(hass, "cool", "cooling")
    await _p1(hass, freezer, 2000)
    assert control.engine.excluded_now == 0


async def test_without_options_nothing_is_excluded(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    assert entry.runtime_data.control.excluded is None
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["control"]["excluded_load"] is None


async def test_panel_now_shows_the_airco(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """SPEC-ui-airco §2.1: now.excluded per state (UI-A1)."""
    from custom_components.zephyr.websocket_api import now_snapshot

    entry = await _install_with_p1(hass, fake_sets)
    assert now_snapshot(hass, entry)["excluded"] is None  # not set up

    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    await _loose(hass, entry, excluded_energy_entity=ENERGY, excluded_climate_entity=CLIMATE)
    await hass.async_block_till_done()
    ex = now_snapshot(hass, entry)["excluded"]
    assert ex["active"] is True and ex["mode"] == "heat" and ex["action"] == "heating"
    assert ex["quality"] == "starting" and ex["has_climate"] is True and ex["blocked_modes"] == ["heat"]

    freezer.tick(timedelta(seconds=500))
    _energy(hass, 115.25)
    await hass.async_block_till_done()
    ex = now_snapshot(hass, entry)["excluded"]
    assert ex["power_w"] == 1800 and ex["quality"] == "ok" and ex["mean_step_interval_s"] == 500

    freezer.tick(timedelta(seconds=1200))  # counter late: > 2 × the interval
    ex = now_snapshot(hass, entry)["excluded"]
    assert ex["quality"] == "fading" and ex["power_w"] < 1800

    _climate(hass, "cool", "cooling")  # cooling may use the battery
    await hass.async_block_till_done()
    ex = now_snapshot(hass, entry)["excluded"]
    assert ex["active"] is False and ex["power_w"] == 0 and ex["mode"] == "cool"


async def test_panel_now_counter_without_climate(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    from custom_components.zephyr.websocket_api import now_snapshot

    _energy(hass, 10.0)
    entry = await _install_with_p1(hass, fake_sets)
    await _loose(hass, entry, excluded_energy_entity=ENERGY)
    await hass.async_block_till_done()
    ex = now_snapshot(hass, entry)["excluded"]
    assert ex["quality"] == "no_climate" and ex["active"] is True and ex["has_climate"] is False


async def test_panel_now_adds_inverters_the_sets_do_not_see(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """Solar now: power sensors added up (kW converted); without them an estimate from the counter."""
    from custom_components.zephyr.websocket_api import now_snapshot

    entry = await _install_with_p1(hass, fake_sets)
    snap = now_snapshot(hass, entry)
    assert snap["solar_external_w"] is None and snap["solar_estimated"] is False
    sets_solar = snap["solar_sets_w"]

    hass.states.async_set("sensor.inverter_a", "1500", {"device_class": "power", "unit_of_measurement": "W"})
    hass.states.async_set("sensor.inverter_b", "0.5", {"device_class": "power", "unit_of_measurement": "kW"})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"p1_entity": P1, "solar_power_entities": ["sensor.inverter_a", "sensor.inverter_b"]}
    )
    await hass.async_block_till_done()
    snap = now_snapshot(hass, entry)
    assert snap["solar_external_w"] == 2000 and snap["solar_estimated"] is False
    assert snap["solar_w"] == sets_solar + 2000
    assert not snap["solar_external_shed_w"]  # nothing on the shed

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "p1_entity": P1,
            "solar_power_entities": ["sensor.inverter_a", "sensor.inverter_b"],
            "solar_shed_entities": ["sensor.inverter_b", "sensor.gone"],
        },
    )
    await hass.async_block_till_done()
    snap = now_snapshot(hass, entry)
    assert snap["solar_external_w"] == 2000 and snap["solar_external_shed_w"] == 500
    # OPDRACHT-schuur-zonder-panelen-backend: an inverter chosen as *shed*, whatever its power.
    from custom_components.zephyr.websocket_api import stroom_view

    assert stroom_view(entry)["shed_solar"] is True


async def test_more_air_conditioners_from_the_panel(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    """OPDRACHT-meerdere-aircos: a list from the panel, a current meter, the sum to the controller."""
    from custom_components.zephyr.websocket_api import now_snapshot, stroom_view

    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    hass.states.async_set("sensor.slaap_kwh", "20.0", {"device_class": "energy", "unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.slaap_a", "5.0", {"device_class": "current", "unit_of_measurement": "A"})
    hass.states.async_set("sensor.l1_v", "240", {"device_class": "voltage", "unit_of_measurement": "V"})
    hass.states.async_set("sensor.wrong", "3", {"unit_of_measurement": "kWh"})
    entry = await _install_with_p1(hass, fake_sets)
    client = await hass_ws_client(hass)
    await _loose(hass, entry, excluded_energy_entity=ENERGY, excluded_climate_entity=CLIMATE)
    await hass.async_block_till_done()

    bad = {"name": "Slaapkamer", "energy_entity": "sensor.slaap_kwh", "power_entity": "sensor.wrong"}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [{"energy_entity": ENERGY}, bad]})
    reply = (await client.receive_json())["result"]
    assert reply["ok"] is False and reply["errors"] == {"1.power_entity": "bad_unit"}

    second = {
        "name": "Slaapkamer",
        "energy_entity": "sensor.slaap_kwh",
        "power_entity": "sensor.slaap_a",
        "voltage_entity": "sensor.l1_v",
        "floor": "first",
    }
    first = {"name": "Woonkamer", "energy_entity": ENERGY, "climate_entity": CLIMATE}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [first, second]})
    reply = (await client.receive_json())["result"]
    assert reply["ok"] and reply["aircos"] == ["airco", "airco_2"]
    await hass.async_block_till_done()
    # Audit 5.6: airco 1 lives in the first consumer only; no loose options.
    assert "excluded_energy_entity" not in entry.options and "excluded_climate_entity" not in entry.options
    assert (consumer_items(entry)[0]["energy_entity"], consumer_items(entry)[0]["climate_entity"]) == (ENERGY, CLIMATE)

    control = entry.runtime_data.control
    assert [a.id for a in control.aircos] == ["airco", "airco_2"]
    freezer.tick(timedelta(seconds=500))
    _energy(hass, 115.25)  # airco 1: 1 800 W from the counter
    await hass.async_block_till_done()
    now = time.monotonic()
    assert control.excluded.loads["airco_2"].power(now) == pytest.approx(5 * 240 * 0.95)
    assert control.excluded.power(now) == pytest.approx(1800 + 5 * 240 * 0.95)

    ex = now_snapshot(hass, entry)["excluded"]
    items = {i["id"]: i for i in ex["items"]}
    assert items["airco_2"]["power_source"] == "current" and items["airco_2"]["quality"] == "measured"
    assert items["airco"]["name"] == "Woonkamer" and ex["power_w"] == round(1800 + 5 * 240 * 0.95)

    view = stroom_view(entry)
    aircos = [d for d in view["devices"] if d["kind"] == "airco"]
    assert [(d["id"], d["floor"]) for d in aircos] == [("airco", "ground"), ("airco_2", "first")]

    await client.send_json_auto_id({"type": "zephyr/settings/get"})
    result = (await client.receive_json())["result"]
    listed = result["aircos"]
    assert [a["meter_kind"] for a in listed] == [None, "current"] and listed[1]["power_factor"] == 0.95
    assert result["weather"]["chosen"] is None
    assert "sensor.l1_v" in listed[1]["suggestions"]["voltage"]

    # Cost log: the total and per air conditioner.
    costs = entry.runtime_data.costs
    boundary = dt_util.now().replace(second=0, microsecond=0)
    await costs.async_close(boundary)
    _energy(hass, 115.5)
    hass.states.async_set("sensor.slaap_kwh", "20.1", {"device_class": "energy", "unit_of_measurement": "kWh"})
    freezer.tick(timedelta(seconds=500))
    await hass.async_block_till_done()
    record = await costs.async_close(boundary + timedelta(minutes=15))
    assert record["excluded_kwh"] == pytest.approx(0.35) and record["aircos_kwh"] == {"airco": 0.25, "airco_2": 0.1}
    assert record["aircos_excluded_kwh"] == {"airco": 0.25, "airco_2": 0.1}  # both run excluded: the same

    diag = await async_get_config_entry_diagnostics(hass, entry)
    listed = diag["control"]["excluded_load"]["aircos"]
    assert [a["id"] for a in listed] == ["airco", "airco_2"] and listed[1]["power_source"] == "current"
    assert "sensor.slaap_a" not in str(diag["control"]["excluded_load"])  # B18: no entity ids


async def test_air_conditioners_on_one_meter_count_once(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    """OPDRACHT-airco-gedeelde-meter: two indoor units on one counter and power meter (multi-split)."""
    from custom_components.zephyr.websocket_api import now_snapshot, stroom_view

    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    hass.states.async_set("climate.slaap", "off", {"hvac_action": "off"})
    hass.states.async_set("sensor.split_w", "1000", {"device_class": "power", "unit_of_measurement": "W"})
    entry = await _install_with_p1(hass, fake_sets)
    client = await hass_ws_client(hass)
    first = {"name": "Woonkamer", "energy_entity": ENERGY, "climate_entity": CLIMATE, "power_entity": "sensor.split_w"}
    second = {"name": "Slaapkamer", "energy_entity": ENERGY, "climate_entity": "climate.slaap", "power_entity": "sensor.split_w"}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [first, second]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()

    control = entry.runtime_data.control
    assert control.excluded.loads["airco"] is control.excluded.loads["airco_2"]
    now = time.monotonic()
    assert control.excluded.power(now) == pytest.approx(1000.0)  # once, not twice
    # The living room stops, the bedroom heats: the meter stays excluded.
    hass.states.async_set("climate.slaap", "heat", {"hvac_action": "heating"})
    _climate(hass, "off", "off")
    await hass.async_block_till_done()
    assert control.excluded.active() and control.excluded.power(time.monotonic()) == pytest.approx(1000.0)

    planner = entry.runtime_data.planner
    assert planner is None or planner.excluded_entity == ENERGY  # each counter once
    items = {i["id"]: i for i in now_snapshot(hass, entry)["excluded"]["items"]}
    assert items["airco"]["shared_with"] == ["airco_2"] and items["airco_2"]["shared_with"] == ["airco"]
    shared = {d["id"]: d["shared_with"] for d in stroom_view(entry)["devices"] if d["kind"] == "airco"}
    assert shared == {"airco": ["airco_2"], "airco_2": ["airco"]}
    hvac = {d["id"]: d["hvac"] for d in stroom_view(entry)["devices"] if d["kind"] == "airco"}
    assert hvac == {"airco": {"mode": "off", "action": "off"}, "airco_2": {"mode": "heat", "action": "heating"}}
    await client.send_json_auto_id({"type": "zephyr/settings/get"})
    listed = (await client.receive_json())["result"]["aircos"]
    assert [a["shared_with"] for a in listed] == [["airco_2"], ["airco"]] and [a["meter_warning"] for a in listed] == [None, None]

    # Cost log: the counter once in the total.
    costs = entry.runtime_data.costs
    boundary = dt_util.now().replace(second=0, microsecond=0)
    await costs.async_close(boundary)
    freezer.tick(timedelta(seconds=500))
    _energy(hass, 115.3)
    await hass.async_block_till_done()
    record = await costs.async_close(boundary + timedelta(minutes=15))
    assert record["excluded_kwh"] == pytest.approx(0.3)
    assert record["aircos_kwh"] == {"airco": 0.3, "airco_2": 0.3}  # the same meter for both members
    view = stroom_view(entry)
    split = [d for d in view["devices"] if d["kind"] == "airco"]
    assert [d["power_w"] for d in split] == [1000, 1000] and [d["today_kwh"] for d in split] == [0.3, 0.3]
    from custom_components.zephyr.stroom_devices import known_today_kwh

    assert known_today_kwh(view["devices"]) == pytest.approx(0.3)  # once in the house total

    diag = await async_get_config_entry_diagnostics(hass, entry)
    listed = diag["control"]["excluded_load"]["aircos"]
    assert listed[0]["shares_meter_with"] == ["2"] and listed[1]["shares_meter_with"] == ["1"]


@pytest.mark.parametrize(("blocked", "excluded_w"), [(["auto"], 0), (["heat"], 800)])
async def test_measured_use_apart_from_the_excluded_part(
    hass: HomeAssistant,
    fake_sets: FakeSets,
    freezer: FrozenDateTimeFactory,
    hass_ws_client: WebSocketGenerator,
    blocked: list[str],
    excluded_w: int,
) -> None:
    """OPDRACHT-airco-gemeten-verbruik: an air conditioner heating while only ``auto`` is blocked
    still shows its use; the part the battery may not feed is 0."""
    from custom_components.zephyr.stroom_devices import known_today_kwh
    from custom_components.zephyr.websocket_api import stroom_view

    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    hass.states.async_set("sensor.airco_w", "800", {"device_class": "power", "unit_of_measurement": "W"})
    entry = await _install_with_p1(hass, fake_sets)
    await _loose(hass, entry, excluded_energy_entity=ENERGY, excluded_climate_entity=CLIMATE, excluded_hvac_modes=blocked)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    first = {"energy_entity": ENERGY, "climate_entity": CLIMATE, "power_entity": "sensor.airco_w"}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [first]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    costs = entry.runtime_data.costs
    boundary = dt_util.now().replace(second=0, microsecond=0)
    await costs.async_close(boundary)
    freezer.tick(timedelta(seconds=500))
    _energy(hass, 115.2)
    await hass.async_block_till_done()
    record = await costs.async_close(boundary + timedelta(minutes=15))
    assert record["aircos_kwh"] == {"airco": pytest.approx(0.2)}
    assert record["aircos_excluded_kwh"] == {"airco": pytest.approx(0.2 if excluded_w else 0.0)}

    view = stroom_view(entry)
    airco = next(d for d in view["devices"] if d["kind"] == "airco")
    assert airco["power_w"] == 800 and airco["excluded_w"] == excluded_w
    assert airco["today_kwh"] == pytest.approx(0.2) and airco["today_complete"] is True
    assert airco["today_excluded_kwh"] == pytest.approx(0.2 if excluded_w else 0.0)
    assert airco["blocked_modes"] == blocked
    assert known_today_kwh(view["devices"]) == pytest.approx(0.2)  # in the airco, not in Overig huis


async def test_modes_per_airco(hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator) -> None:
    """OPDRACHT-airco-standen: each air conditioner its own modes; empty = always from the battery, still counted."""
    _energy(hass, 100.0)
    _climate(hass, "cool", "cooling")
    hass.states.async_set("sensor.slaap_kwh", "20.0", {"device_class": "energy", "unit_of_measurement": "kWh"})
    hass.states.async_set("climate.slaap", "heat", {"hvac_action": "heating"})
    entry = await _install_with_p1(hass, fake_sets)
    client = await hass_ws_client(hass)
    first = {"name": "Woonkamer", "energy_entity": ENERGY, "climate_entity": CLIMATE, "excluded_modes": []}
    second = {"name": "Slaapkamer", "energy_entity": "sensor.slaap_kwh", "climate_entity": "climate.slaap", "excluded_modes": ["heat"]}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [first, second]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    stored = consumer_items(entry)
    assert stored[0]["excluded_modes"] == [] and stored[0]["not_from_battery"] is False
    assert stored[1]["excluded_modes"] == ["heat"] and stored[1]["not_from_battery"] is True
    control = entry.runtime_data.control
    assert [a.id for a in control.aircos] == ["airco_2"]  # only the bedroom stays out of the battery
    assert [a.id for a in control.consumers] == ["airco", "airco_2"]  # both counted
    await client.send_json_auto_id({"type": "zephyr/settings/get"})
    result = (await client.receive_json())["result"]
    assert "heat" in result["airco_modes"] and len(result["airco_modes"]) == 6
    assert [a["excluded_modes"] for a in result["aircos"]] == [[], ["heat"]]
    # An older panel that sends no modes keeps what is stored.
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [{**first, "excluded_modes": ["cool"]}, {**second}]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    older = [{k: v for k, v in a.items() if k != "excluded_modes"} for a in (first, second)]
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": older})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    assert [a["excluded_modes"] for a in consumer_items(entry)] == [["cool"], ["heat"]]


async def test_the_loose_air_conditioner_settings_are_gone(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    """Audit 5.6: airco 1's counter, climate entity and the shared modes are no settings any more."""
    _energy(hass, 100.0)
    entry = await _install_with_p1(hass, fake_sets)
    client = await hass_ws_client(hass)
    changes = {"excluded_energy_entity": ENERGY, "excluded_hvac_modes": []}
    await client.send_json_auto_id({"type": "zephyr/settings/set", "changes": changes})
    reply = await client.receive_json()
    assert reply["result"] == {"ok": False, "errors": {"excluded_energy_entity": "unknown_key", "excluded_hvac_modes": "unknown_key"}}
    assert "excluded_energy_entity" not in entry.options


async def test_the_loose_options_of_an_older_installation_move_into_the_first_consumer(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """Audit 5.6: at the start the loose options go; the first consumer keeps the counter, the
    climate entity and the shared modes it used."""
    _energy(hass, 100.0)
    _climate(hass, "cool", "cooling")
    entry = await _install_with_p1(hass, fake_sets)
    await _loose(hass, entry, excluded_energy_entity=ENERGY, excluded_climate_entity=CLIMATE, excluded_hvac_modes=["cool"])
    entry = hass.config_entries.async_get_entry(entry.entry_id)
    assert not {"excluded_energy_entity", "excluded_climate_entity", "excluded_hvac_modes", "consumers_loose_seen"} & set(entry.options)
    first = consumer_items(entry)[0]
    assert (first["energy_entity"], first["climate_entity"], first["excluded_modes"]) == (ENERGY, CLIMATE, ["cool"])
    control = entry.runtime_data.control
    assert control.excluded is not None and control.excluded.active()  # cooling is kept off the battery


async def test_shared_meter_without_modes_still_counts_once(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    """Two air conditioners on one meter, both without blocked modes: ordinary consumers, still one meter."""
    from custom_components.zephyr.stroom_devices import known_today_kwh
    from custom_components.zephyr.websocket_api import stroom_view

    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    hass.states.async_set("climate.slaap", "off", {"hvac_action": "off"})
    entry = await _install_with_p1(hass, fake_sets)
    client = await hass_ws_client(hass)
    first = {"name": "Woonkamer", "energy_entity": ENERGY, "climate_entity": CLIMATE, "excluded_modes": []}
    second = {"name": "Slaapkamer", "energy_entity": ENERGY, "climate_entity": "climate.slaap", "excluded_modes": []}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [first, second]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()

    devices = [d for d in stroom_view(entry)["devices"] if d["kind"] == "airco"]
    assert {d["id"]: d["shared_with"] for d in devices} == {"airco": ["airco_2"], "airco_2": ["airco"]}
    assert {d["id"]: d["hvac"]["mode"] for d in devices} == {"airco": "heat", "airco_2": "off"}
    same = [{**d, "today_kwh": 0.7} for d in devices]
    assert known_today_kwh(same) == pytest.approx(0.7)


async def test_two_counters_on_one_power_meter_count_the_outdoor_unit_once(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    """OPDRACHT-airco-buitenunit-stroom: own counters, one meter for the outdoor unit (same entity):
    the power once, the kWh per unit; ``power_shared_with`` in the views and the diagnostics."""
    from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics
    from custom_components.zephyr.websocket_api import stroom_view

    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    hass.states.async_set("sensor.slaap_kwh", "20.0", {"unit_of_measurement": "kWh"})
    hass.states.async_set("climate.slaap", "heat", {"hvac_action": "heating"})
    hass.states.async_set("sensor.buiten_w", "300", {"unit_of_measurement": "W", "device_class": "power"})
    entry = await _install_with_p1(hass, fake_sets)
    client = await hass_ws_client(hass)
    first = {"name": "Woonkamer", "energy_entity": ENERGY, "climate_entity": CLIMATE, "power_entity": "sensor.buiten_w"}
    second = {
        "name": "Slaapkamer",
        "energy_entity": "sensor.slaap_kwh",
        "climate_entity": "climate.slaap",
        "power_entity": "sensor.buiten_w",
    }
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [first, second]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    control = entry.runtime_data.control
    assert control is not None and control.excluded is not None
    hass.states.async_set("sensor.buiten_w", "310", {"unit_of_measurement": "W", "device_class": "power"})
    await hass.async_block_till_done()

    assert control.power_shared_with() == {
        "airco": {"with": ["airco_2"], "how": "same_entity"},
        "airco_2": {"with": ["airco"], "how": "same_entity"},
    }
    now = __import__("time").monotonic()
    assert control.excluded.used_power(now) == pytest.approx(310)  # not 620
    assert control.excluded.power(now) == pytest.approx(310)
    devices = {d["id"]: d for d in stroom_view(entry)["devices"] if d["kind"] == "airco"}
    assert devices["airco"]["power_shared_with"] == ["airco_2"] and devices["airco"]["shared_with"] == []
    diag = await async_get_config_entry_diagnostics(hass, entry)
    aircos = diag["control"]["excluded_load"]["aircos"]
    assert aircos[1]["power_shared_with"] == ["1"] and aircos[1]["power_shared_how"] == "same_entity"


async def test_an_ordinary_consumer_on_the_same_outdoor_unit_is_grouped_too(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    """A unit without a blocked mode (may run from the battery) and one with: still one outdoor unit."""
    from custom_components.zephyr.websocket_api import stroom_view

    _energy(hass, 115.0)
    _climate(hass, "heat", "heating")
    hass.states.async_set("sensor.slaap_kwh", "20.0", {"unit_of_measurement": "kWh"})
    hass.states.async_set("climate.slaap", "heat", {"hvac_action": "heating"})
    hass.states.async_set("sensor.buiten_a", "1.4", {"unit_of_measurement": "A", "device_class": "current"})
    entry = await _install_with_p1(hass, fake_sets)
    client = await hass_ws_client(hass)
    first = {"name": "Woonkamer", "energy_entity": ENERGY, "climate_entity": CLIMATE, "power_entity": "sensor.buiten_a"}
    second = {
        "name": "Slaapkamer",
        "energy_entity": "sensor.slaap_kwh",
        "climate_entity": "climate.slaap",
        "power_entity": "sensor.buiten_a",
        "excluded_modes": [],
    }
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [first, second]})
    assert (await client.receive_json())["result"]["ok"]
    await hass.async_block_till_done()
    control = entry.runtime_data.control
    assert control is not None
    assert control.power_shared_with()["airco_2"] == {"with": ["airco"], "how": "same_entity"}
    devices = {d["id"]: d for d in stroom_view(entry)["devices"] if d["kind"] == "airco"}
    assert devices["airco_2"]["power_shared_with"] == ["airco"] and devices["airco"]["power_shared_with"] == ["airco_2"]


async def test_a_load_of_zephyr_control_keeps_its_id_and_mark_when_the_panel_saves(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    """SPEC-zephyr-control Z5: the only consumer is Control's; saving the list in the panel (which
    does not send ``by``) keeps its id and its mark."""
    hass.states.async_set("sensor.charger_kwh", "10", {"device_class": "energy", "unit_of_measurement": "kWh"})
    entry = await _install_with_p1(hass, fake_sets)
    data = {"load": "ev", "kind": "ev", "energy_entity": "sensor.charger_kwh"}
    await hass.services.async_call("zephyr", "register_load", data, blocking=True, return_response=True)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    item = {"id": "ev", "name": "Laadpaal", "energy_entity": "sensor.charger_kwh", "kind": "ev", "floor": "ground"}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [item]})
    reply = (await client.receive_json())["result"]
    assert reply["ok"] and reply["aircos"] == ["ev"]
    await hass.async_block_till_done()
    consumers = entry.runtime_data.control.consumers
    assert [(c.id, c.name, c.by, c.floor) for c in consumers] == [("ev", "Laadpaal", "zephyr_control", "ground")]
    # Control registers again at its next start: the name and floor of the panel stay.
    result = await hass.services.async_call("zephyr", "register_load", data, blocking=True, return_response=True)
    assert result["load"] == "ev"
    await hass.async_block_till_done()
    assert entry.runtime_data.control.consumers[0].floor == "ground"


def test_rest_of_the_house_keeps_hidden_consumers_but_never_the_charge_point() -> None:
    """OPDRACHT-ui-laadpaal-in-huis-en-vandaag: a consumer hidden in the picture has no row, so its
    kWh stay in the rest; a charge point always has its row, hidden or not."""
    from custom_components.zephyr.stroom_devices import known_today_kwh

    devices = [
        {"id": "hp", "kind": "heat_pump", "shown": True, "today_kwh": 19.1},
        {"id": "dry", "kind": "dryer", "shown": False, "today_kwh": 1.0},
        {"id": "ev", "kind": "ev", "shown": False, "today_kwh": 1.3},
    ]
    assert known_today_kwh(devices) == pytest.approx(20.4)


async def test_a_consumer_on_the_sets_breaker_lowers_their_charging(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    """Z8d: a charge point on the sets' breaker; the sets charge only what it leaves."""
    from custom_components.zephyr.websocket_api import now_snapshot

    _energy(hass, 115.0)
    entry = await _install_with_p1(hass, fake_sets)
    hass.states.async_set("sensor.ev_kwh", "300.0", {"device_class": "energy", "unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.ev_w", "11040", {"device_class": "power", "unit_of_measurement": "W"})
    client = await hass_ws_client(hass)
    ev = {"name": "Laadpaal", "energy_entity": "sensor.ev_kwh", "kind": "ev", "sets_breaker": "all"}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [{"energy_entity": ENERGY}, ev]})
    reply = (await client.receive_json())["result"]
    assert reply["ok"] is False and reply["errors"] == {"1.sets_breaker": "needs_meter"}

    ev["power_entity"] = "sensor.ev_w"
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [{"energy_entity": ENERGY}, ev]})
    assert (await client.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    control = entry.runtime_data.control
    assert [c.sets_breaker for c in control.consumers] == [None, "all"]
    # Without a group fuse there is no breaker to share.
    assert control.breaker_consumers() == [] and now_snapshot(hass, entry)["shared_breaker"] is None

    await client.send_json_auto_id({"type": "zephyr/settings/set", "changes": {"group_fuse": 20, "fuse_margin": 90}})
    assert (await client.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    control = entry.runtime_data.control
    await _p1(hass, freezer, 0)
    assert control.engine.shared_breaker_w == pytest.approx({"L1": 3680, "L2": 3680, "L3": 3680})
    snap = now_snapshot(hass, entry)["shared_breaker"]
    assert snap["cap_w"] == 4140 and snap["charge_room_w"] == {"L1": 460, "L2": 460, "L3": 460}
    assert snap["consumers"] == [{"id": "airco_2", "name": "Laadpaal", "w": 11040, "phases": "all", "stale": False}]
    assert snap["limiting"] is True
    assert control.sets_charge_cap_kw(control.engine.shared_breaker_w) == pytest.approx(0.46)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["shared_breaker"]["consumers"] == [{"id": "airco_2", "w": 11040, "phases": "all", "stale": False}]
    assert "Laadpaal" not in str(diag["shared_breaker"])
    # The breaker's own current sensor: what is not the sets counts too (the larger of the two).
    hass.states.async_set("sensor.breaker_l1", "20", {"device_class": "current", "unit_of_measurement": "A"})
    await client.send_json_auto_id({"type": "zephyr/settings/set", "changes": {"group_l1_current_entity": "sensor.breaker_l1"}})
    assert (await client.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    control = entry.runtime_data.control
    await _p1(hass, freezer, 0)
    assert control.breaker_sensor_w["L1"] == pytest.approx(
        4600
        - sum(  # 20 A × 230 V less the sets on L1
            max(v.report.grid_input_power, v.report.output_home_power) for v in control._views() if v.phase == "L1" and v.report is not None
        )
    )
    assert control.engine.shared_breaker_w["L2"] == pytest.approx(3680)
    assert now_snapshot(hass, entry)["shared_breaker"]["sensors_w"]["L1"] == round(control.breaker_sensor_w["L1"])
    # The panel does not send the field: it stays.
    ev.pop("sets_breaker")
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [{"energy_entity": ENERGY}, ev]})
    assert (await client.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    assert [c.sets_breaker for c in entry.runtime_data.control.consumers] == [None, "all"]


async def test_the_highest_power_of_a_consumer_is_in_the_view(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPDRACHT-ui-reservering: the default power of a reservation, from 30 days of statistics."""
    from custom_components.zephyr import planner_const

    _energy(hass, 115.0)
    client = await hass_ws_client(hass)
    entry = await _install_with_p1(hass, fake_sets)
    hass.states.async_set("sensor.ev_kwh", "300.0", {"device_class": "energy", "unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.ev_w", "0", {"device_class": "power", "unit_of_measurement": "W"})
    ev = {"name": "Laadpaal", "energy_entity": "sensor.ev_kwh", "power_entity": "sensor.ev_w", "kind": "ev"}
    await client.send_json_auto_id({"type": "zephyr/aircos/update", "aircos": [{"energy_entity": ENERGY}, ev]})
    assert (await client.receive_json())["result"]["ok"] is True
    await hass.async_block_till_done()
    asked: list[list[str]] = []

    async def fake_max(_hass: HomeAssistant, _start: object, _end: object, ids: list[str]) -> dict[str, float]:
        asked.append(ids)
        return {"sensor.ev_w": 7380.4}

    monkeypatch.setattr(planner_const, "max_statistics", fake_max)
    hass.config.components.add("recorder")
    control = entry.runtime_data.control
    await control._refresh_max_power()
    assert asked == [["sensor.ev_w"]] and control.consumer_max_w == {"airco_2": 7380}
    await client.send_json_auto_id({"type": "zephyr/settings/get"})
    aircos = (await client.receive_json())["result"]["aircos"]
    assert [a.get("max_power_w") for a in aircos] == [None, 7380]
    # The irregular setting counts only for a consumer kept off the battery (an EV by default is).
    assert [a["irregular_applies"] for a in aircos] == [True, True]
    assert [a["irregular_effective"] for a in aircos] == [False, True]


async def test_services_that_change_zephyr_need_an_admin(hass: HomeAssistant, fake_sets: FakeSets, hass_read_only_user: Any) -> None:
    """The services that change the configuration, drive the battery, write a file or change stored
    data are admin services, like the matching websocket commands: a user without admin rights is
    refused, a call without a user (another integration, an automation) still works."""
    from homeassistant.core import Context
    from homeassistant.exceptions import Unauthorized

    hass.states.async_set("sensor.charger_kwh", "10", {"device_class": "energy", "unit_of_measurement": "kWh"})
    await _install_with_p1(hass, fake_sets)
    data = {"load": "ev", "kind": "ev", "energy_entity": "sensor.charger_kwh"}
    user = Context(user_id=hass_read_only_user.id)
    calls = {
        "register_load": data,
        "unregister_load": {"load": "ev"},
        "add_appliance": {"name": "Dryer"},
        "test_command": {"power": 100},
        "measure_small_power": {},
        "export_costs": {},
        "repair_day": {"date": "2027-01-01"},
        "reset_profile": {},
    }
    for service, args in calls.items():
        with pytest.raises(Unauthorized):
            await hass.services.async_call("zephyr", service, args, blocking=True, context=user, return_response=service == "add_appliance")
    await hass.services.async_call("zephyr", "register_load", data, blocking=True, return_response=True)
