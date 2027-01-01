"""Install ZEPHYR, read sets, entities, offline handling, diagnostics."""

from __future__ import annotations

import dataclasses
import time
from datetime import timedelta
from ipaddress import IPv4Address
from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics

from .conftest import FakeSets

SERIAL_1 = "EEB4AEXAMPLE001"
SERIAL_2 = "EEB4AEXAMPLE002"


async def _install(hass: HomeAssistant, host: str = "10.0.0.10") -> config_entries.ConfigEntry[Any]:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": host})
    assert result["type"] is FlowResultType.CREATE_ENTRY, result
    await hass.async_block_till_done()
    return hass.config_entries.async_entries(DOMAIN)[0]


async def _tick(hass: HomeAssistant, seconds: float = 5.5) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def test_install_creates_entities(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "deliver_760")
    entry = await _install(hass)
    assert entry.title == "ZEPHYR"
    assert len(entry.subentries) == 1

    assert float(hass.states.get("sensor.zephyr_set_1_state_of_charge").state) == 54
    # Recorder §2.4/§2.5: with one set the power per set duplicates the total: off by default.
    registry = er.async_get(hass)
    for key in ("power", "pack_power", "discharge_power", "charge_power", "setpoint"):
        item = registry.async_get(f"sensor.zephyr_set_1_{key}")
        assert item is not None and item.disabled_by is er.RegistryEntryDisabler.INTEGRATION, key
        assert hass.states.get(f"sensor.zephyr_set_1_{key}") is None
    for key in ("grid_power", "charge_power", "discharge_power"):
        item = registry.async_get(f"sensor.zephyr_{key}")
        assert item is not None and item.disabled_by is er.RegistryEntryDisabler.INTEGRATION, key
    assert hass.states.get("sensor.zephyr_set_1_status").state == "discharging"
    assert float(hass.states.get("sensor.zephyr_set_1_capacity").state) == pytest.approx(11.04)
    assert hass.states.get("binary_sensor.zephyr_set_1_online").state == "on"
    assert hass.states.get("binary_sensor.zephyr_set_1_fault").state == "off"

    assert float(hass.states.get("sensor.zephyr_state_of_charge").state) == 54
    assert float(hass.states.get("sensor.zephyr_capacity").state) == pytest.approx(11.04)
    assert float(hass.states.get("sensor.zephyr_power").state) == -760
    assert float(hass.states.get("sensor.zephyr_pack_power").state) < 0  # #781: out of the packs
    assert hass.states.get("sensor.zephyr_sets_online").state == "1"


async def test_nothing_is_written(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "deliver_760")
    await _install(hass)
    await _tick(hass)
    await _tick(hass)
    assert fake_sets.writes == []
    assert fake_sets.reads["10.0.0.10"] >= 3


async def test_cannot_connect(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "10.0.0.99"})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_second_set_via_user_flow_becomes_subentry(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "deliver_760")
    fake_sets.add("10.0.0.11", "charge_2400", serial=SERIAL_2, electricLevel=20)
    entry = await _install(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "10.0.0.11"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "set_added"
    await hass.async_block_till_done()
    assert len(entry.subentries) == 2
    assert float(hass.states.get("sensor.zephyr_set_2_state_of_charge").state) == 20
    # Totals: capacity-weighted SOC, net power of both sets.
    assert float(hass.states.get("sensor.zephyr_capacity").state) == pytest.approx(22.08)
    assert float(hass.states.get("sensor.zephyr_state_of_charge").state) == pytest.approx(37.0)
    assert float(hass.states.get("sensor.zephyr_power").state) == pytest.approx(-760 + 2386)


async def test_subentry_flow_and_limit(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    # Six sets (B27; a tester with 6 × SolarFlow 800), a seventh is refused.
    hosts = [f"10.0.0.{n}" for n in range(11, 17)]
    fake_sets.add("10.0.0.10", "standby")
    for i, host in enumerate(hosts, start=2):
        fake_sets.add(host, "standby", serial=f"EEB4AEXAMPLE00{i}")
    entry = await _install(hass)
    for host in hosts[:5]:
        result = await hass.config_entries.subentries.async_init((entry.entry_id, "set"), context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"host": host})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
    assert len(entry.subentries) == 6
    result = await hass.config_entries.subentries.async_init((entry.entry_id, "set"), context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "max_sets"
    # M7a: per set the history of the last 24 h and the offline episodes in the diagnostics.
    from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert len(diag["sets"]) == 6
    first = diag["sets"][0]
    assert first["history"]["columns"][:3] == ["time", "soc", "battery_w"] and first["history"]["rows"]
    assert first["health"]["episodes"] == []
    # M7b: ZEPHYR's setpoint per set next to the real power; the distributor (shadow mode).
    assert first["history"]["columns"][7] == "zephyr_w"  # temperatures after it (0.8.242)
    distributor = diag["control"]["distributor"]
    assert distributor is None or distributor["counts"]["violations"] == 0


async def test_subentry_flow_rejects_known_set(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "standby")
    fake_sets.add("10.0.0.20", "standby")  # same serial number, other address
    entry = await _install(hass)
    result = await hass.config_entries.subentries.async_init((entry.entry_id, "set"), context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"host": "10.0.0.20"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


def _zeroconf(host: str) -> ZeroconfServiceInfo:
    return ZeroconfServiceInfo(
        ip_address=IPv4Address(host),
        ip_addresses=[IPv4Address(host)],
        port=80,
        hostname="zendure.local.",
        type="_zendure._tcp.local.",
        name="Zendure._zendure._tcp.local.",
        properties={},
    )


async def test_zeroconf_discovery_installs(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "standby")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_zeroconf("10.0.0.10")
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"]["model"] == "SolarFlow 2400 Pro"
    assert result["description_placeholders"]["serial"] == "…E001"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_zeroconf_follows_new_ip_address(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "standby")
    entry = await _install(hass)
    fake_sets.add("10.0.0.50", "standby")  # same set, new address
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_zeroconf("10.0.0.50")
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    await hass.async_block_till_done()
    sub = next(iter(entry.subentries.values()))
    assert sub.data["host"] == "10.0.0.50"


async def test_offline_after_three_failed_reads(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "deliver_760")
    await _install(hass)
    fake_sets.fail("10.0.0.10")
    await _tick(hass)
    await _tick(hass)
    assert hass.states.get("binary_sensor.zephyr_set_1_online").state == "on"
    await _tick(hass)
    assert hass.states.get("binary_sensor.zephyr_set_1_online").state == "off"
    assert hass.states.get("sensor.zephyr_set_1_status").state == "offline"
    assert hass.states.get("sensor.zephyr_set_1_state_of_charge").state == "unavailable"
    assert hass.states.get("sensor.zephyr_set_1_solar_power").state == "unavailable"  # throttled, but offline at once
    # Energy totals keep the last known values for five minutes.
    assert float(hass.states.get("sensor.zephyr_capacity").state) == pytest.approx(11.04)
    assert hass.states.get("sensor.zephyr_sets_online").state == "0"

    fake_sets.add("10.0.0.10", "deliver_760")
    await _tick(hass)
    assert hass.states.get("binary_sensor.zephyr_set_1_online").state == "off"  # needs two good reads
    await _tick(hass)
    assert hass.states.get("binary_sensor.zephyr_set_1_online").state == "on"


async def test_unreachable_set_does_not_block_setup(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "standby")
    entry = await _install(hass)
    fake_sets.fail("10.0.0.10")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert hass.states.get("binary_sensor.zephyr_set_1_online").state == "off"


async def test_other_serial_at_address_raises_issue(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "standby")
    await _install(hass)
    fake_sets.add("10.0.0.10", "standby", serial="OTHERSET0000001")
    for _ in range(3):
        await _tick(hass)
    assert hass.states.get("binary_sensor.zephyr_set_1_online").state == "off"
    assert ir.async_get(hass).async_get_issue(
        DOMAIN, f"serial_mismatch_{next(iter(hass.config_entries.async_entries(DOMAIN)[0].subentries))}"
    )


async def test_diagnostics_hide_serials_and_addresses(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "deliver_760")
    entry = await _install(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    assert SERIAL_1 not in text
    assert "EXAMPLE000" not in text  # pack serials
    assert "10.0.0.10" not in text
    pack = diag["sets"][0]["report"]["packData"][0]
    assert pack["sn_prefix"] == "J"
    assert diag["sets"][0]["capacity"]["capacity_kwh"] == pytest.approx(11.04)
    assert diag["totals"]["power"] == -760
    # 26/27-12: the new parts are in the diagnostics (none of them with a purchase price).
    for key in ("boilers", "payback", "forecast_scores"):
        assert key in diag
    assert "recharge_log" in diag["control"]
    assert "plan_check" in diag["costs"]
    assert "purchase_eur" not in str(diag.get("payback"))


async def test_unknown_pack_gives_repair_and_manual_capacity(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    data = fake_sets.add("10.0.0.10", "standby")
    data["packData"][1]["sn"] = "XO2AEXAMPLE0002"
    entry = await _install(hass)
    subentry_id = next(iter(entry.subentries))
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"unknown_pack_{subentry_id}")
    assert issue is not None
    assert issue.translation_placeholders == {"number": "1", "packs": "XO2A… (packType 350)"}
    assert float(hass.states.get("sensor.zephyr_set_1_capacity").state) == pytest.approx(11.04 - 2.88)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["sets"][0]["capacity"]["unknown_packs"] == [{"pack_type": 350, "serial_prefix": "XO2A"}]
    assert "XO2AEXAMPLE0002" not in str(diag)

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "set"), context={"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": subentry_id}
    )
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"capacity_override": 11.04})
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.zephyr_set_1_capacity").state) == pytest.approx(11.04)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"unknown_pack_{subentry_id}") is None


@pytest.mark.parametrize(
    ("language", "name", "model"),
    [("en", "ZEPHYR Application", "Control and planner"), ("nl", "ZEPHYR Applicatie", "Regeling en planner")],
)
async def test_installation_device_name_and_ids(hass: HomeAssistant, fake_sets: FakeSets, language: str, name: str, model: str) -> None:
    """The installation device is *ZEPHYR Applicatie* (0.8.73); new entity ids stay ``zephyr_…``."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    hass.config.language = language
    fake_sets.add("10.0.0.10", "deliver_760")
    entry = await _install(hass)
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.entry_id)})
    assert device is not None
    assert device.name == name and device.model == model
    assert hass.states.get("sensor.zephyr_state_of_charge") is not None
    ids = [e.entity_id for e in er.async_entries_for_device(er.async_get(hass), device.id)]
    assert ids and not [i for i in ids if "applica" in i]


async def test_a_pack_added_is_logged_and_flags_a_fixed_capacity(
    hass: HomeAssistant, fake_sets: FakeSets, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A set with an extra pack: a set event and a log line; with the capacity filled in by hand a
    repair (the override wins, so the new pack would not count)."""
    import copy

    from custom_components.zephyr import coordinator as coordinator_module

    monkeypatch.setattr(coordinator_module, "PACKS_STABLE", 0.0)
    data = fake_sets.add("10.0.0.10", "standby")
    entry = await _install(hass)
    subentry_id = next(iter(entry.subentries))
    coordinator = entry.runtime_data.coordinators[subentry_id]
    coordinator.capacity_override = 5.0
    before = len(data["packData"])
    extra = copy.deepcopy(data["packData"][-1])
    extra["sn"] = extra["sn"][:-1] + "9"
    data["packData"].append(extra)
    data["properties"]["packNum"] = before + 1
    await coordinator.async_refresh()  # a new count: a candidate
    await coordinator.async_refresh()  # still there: accepted
    await hass.async_block_till_done()
    kinds = [e for e in coordinator.events if e[1] == "packs"]
    assert kinds and kinds[-1][2]["packs"] == [before, before + 1]
    assert kinds[-1][2]["kwh"][1] > kinds[-1][2]["kwh"][0]
    control = entry.runtime_data.control
    assert control is not None and any(line.get("event") == "packs" for line in control.log_file.log)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"pack_added_capacity_fixed_{subentry_id}")
    assert issue is not None and issue.translation_placeholders["new"] == str(before + 1)
    assert issue.translation_placeholders["override"] == "5"


async def test_a_closed_pv_in_ac_port_gives_a_repair_while_sun_is_expected(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """OPDRACHT-mix-pv-in-ac-poort (c): the port in the set view and the diagnostics; a repair while
    it is closed and the plan expects sun now, gone when it opens."""

    from homeassistant.helpers import issue_registry as ir

    from custom_components.zephyr.const import DOMAIN

    data = fake_sets.add("10.0.0.10", "deliver_760", pvacSwitch=0, acCouplingState=32768)
    entry = await _install(hass)
    control = entry.runtime_data.control
    control._solar_expected_kw = lambda: 1.5  # type: ignore[method-assign]
    await _tick(hass)
    issues = ir.async_get(hass)
    key = next(iter(entry.runtime_data.coordinators))
    # OPDRACHT-mix-4000-vermogen-en-meldingen §2: closed by default; never AC solar → no repair.
    assert issues.async_get_issue(DOMAIN, "ac_pv_port_closed") is None and control.ac_pv_inverter(key) is False
    control._keep_ac_pv_seen(key, 400.0)  # it had 400 W of AC solar: kept over a restart
    coordinator = entry.runtime_data.coordinators[key]
    assert entry.subentries[coordinator.subentry_id].data["ac_pv_sustained_w"] == 400
    control._ac_pv_checked = -1e9
    await _tick(hass)
    assert control.ac_pv_inverter(key) is True
    assert issues.async_get_issue(DOMAIN, "ac_pv_port_closed") is not None
    view = control.ac_pv_view(key)
    assert view is not None and view["port"] == "closed" and view["coupling_state"] == 32768
    data["properties"]["pvacSwitch"] = 1
    for _ in range(6):  # the next report, then the next check
        control._ac_pv_checked = -1e9
        await _tick(hass)
    assert issues.async_get_issue(DOMAIN, "ac_pv_port_closed") is None
    # The user says there is no inverter on that port: never a repair, not counted.
    from custom_components.zephyr.coordinator import SetOwn

    coordinator.own = SetOwn.from_data({"ac_pv_inverter": "no"})
    assert control.ac_pv_inverter(key) is False


async def test_a_set_with_a_pv_in_ac_port_shows_its_ac_solar(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """OPDRACHT-sensor-ac-zon-mix: the estimated AC solar of a Mix's PV-IN AC port as a sensor; the
    set's solar power (DC) stays what it is. A set without the port has no such sensor."""
    fake_sets.add("10.0.0.10", "deliver_760", pvacSwitch=1, packInputPower=0)  # 760 W out, none from the packs
    entry = await _install(hass)
    await _tick(hass)
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    report = coordinator.data.report
    assert report.ac_pv_power == pytest.approx(760, abs=5) and report.solar_power == 0
    state = hass.states.get("sensor.zephyr_set_1_ac_solar_power")
    assert state is not None and state.attributes["unit_of_measurement"] == "W"
    assert float(state.state) == pytest.approx(round(report.ac_pv_power), abs=1)
    assert float(hass.states.get("sensor.zephyr_set_1_solar_power").state) == report.solar_power


async def test_a_set_without_a_pv_in_ac_port_has_no_ac_solar_sensor(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    fake_sets.add("10.0.0.10", "deliver_760")
    await _install(hass)
    await _tick(hass)
    assert hass.states.get("sensor.zephyr_set_1_ac_solar_power") is None
    assert hass.states.get("sensor.zephyr_set_1_solar_power") is not None


async def test_energy_available_and_to_full(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """Issue #572: kWh above the minimum and until the maximum, in total and per set, with the
    limits used; the AC side as attributes; a set's own minimum counts."""
    fake_sets.add("10.0.0.10", "deliver_760")  # 54 %, 11.04 kWh, the set's own limits 10–100 %
    entry = await _install(hass)
    await _tick(hass)
    control = entry.runtime_data.control
    s = control.engine.settings
    floor, ceil = max(s.min_soc, 10.0), min(s.max_soc, 100.0)
    available = (54 - floor) / 100 * 11.04
    to_full = (ceil - 54) / 100 * 11.04
    total = hass.states.get("sensor.zephyr_energy_available")
    assert float(total.state) == pytest.approx(available, abs=0.01)
    assert float(total.attributes["available_ac_kwh"]) < available
    assert float(hass.states.get("sensor.zephyr_energy_to_full").state) == pytest.approx(to_full, abs=0.01)
    per_set = hass.states.get("sensor.zephyr_set_1_energy_available")
    assert float(per_set.state) == pytest.approx(available, abs=0.01)
    assert per_set.attributes["floor_soc"] == floor and per_set.attributes["ceil_soc"] == ceil
    assert float(hass.states.get("sensor.zephyr_set_1_energy_to_full").state) == pytest.approx(to_full, abs=0.01)
    # A set's own minimum of 25 %: the floor for that set.
    key = next(iter(entry.runtime_data.coordinators))
    entry.runtime_data.coordinators[key].own = dataclasses.replace(entry.runtime_data.coordinators[key].own, min_soc=25.0)
    await _tick(hass)
    per_set = hass.states.get("sensor.zephyr_set_1_energy_available")
    assert per_set.attributes["floor_soc"] == 25.0 and float(per_set.state) == pytest.approx((54 - 25) / 100 * 11.04, abs=0.01)


async def test_the_battery_on_stroom_is_the_packs_not_the_own_solar(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """OPDRACHT-mix-4000-vermogen-en-meldingen §5: a set with its own DC solar sends that solar to
    the house over the same output. The battery is the packs, so house = grid + solar − battery."""
    from custom_components.zephyr.ws_now import now_snapshot

    data = fake_sets.add("10.0.0.10", "deliver_760")
    data["properties"].update(
        {
            "solarInputPower": 141,
            "solarPower1": 141,
            "packInputPower": 328,
            "outputPackPower": 0,
            "outputHomePower": 469,
            "gridInputPower": 0,
            "gridOffPower": 0,
        }
    )
    entry = await _install(hass)
    await _tick(hass)
    snap = now_snapshot(hass, entry)
    assert snap["battery_w"] == -328 and snap["exchange_w"] == -469 and snap["solar_sets_w"] == 141
    house = 0 + snap["solar_sets_w"] - snap["battery_w"]
    # OPDRACHT-suggesties S1: the usable energy, as sensor.zephyr_energy_available.
    room = entry.runtime_data.control.energy_room
    assert snap["energy_available"] == {
        "kwh": room["available_kwh"],
        "ac_kwh": room["available_ac_kwh"],
        "above_buffer_kwh": room.get("above_buffer_kwh"),
    }
    assert snap["energy_available"]["ac_kwh"] < snap["energy_available"]["kwh"]
    assert house == 469  # what came out of the set: not 610
    data["properties"].update({"solarInputPower": 300, "solarPower1": 300, "packInputPower": 0, "outputHomePower": 300})
    await entry.runtime_data.coordinators[next(iter(entry.runtime_data.coordinators))].async_refresh()
    snap = now_snapshot(hass, entry)
    assert snap["battery_w"] == 0 and snap["exchange_w"] == -300


async def test_ac_solar_counts_only_when_it_holds_in_daylight(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """OPDRACHT-mix-4000-vermogen-en-meldingen §2 (14-12): a peak of 126 W when the set wakes at
    night is no inverter on the AC port; AC solar that holds 3 checks while sun is expected is.
    An old single reading below 200 W is not trusted, one of 400 W is."""
    from custom_components.zephyr.const import CONF_SET_AC_PV_SEEN_OLD

    fake_sets.add("10.0.0.10", "deliver_760", pvacSwitch=0, acCouplingState=32768)
    entry = await _install(hass)
    control = entry.runtime_data.control
    key = next(iter(entry.runtime_data.coordinators))
    coordinator = entry.runtime_data.coordinators[key]
    await _tick(hass)
    sun = {"kw": 0.0}
    control._solar_expected_kw = lambda: sun["kw"]  # type: ignore[method-assign]

    async def check(watts: float) -> None:
        data = coordinator.data
        coordinator.data = dataclasses.replace(data, report=dataclasses.replace(data.report, ac_pv_power=watts))
        control._ac_pv_checked = -1e9
        control._watch_ac_pv(time.monotonic())
        coordinator.data = data

    for watts in (126, 126, 126):  # at night: not counted however long
        await check(watts)
    assert control.ac_pv_inverter(key) is False and control.ac_pv_seen[key]["peak_w"] == 126
    sun["kw"] = 1.0
    for watts in (300, 0, 300, 300):  # a dip breaks the run
        await check(watts)
    assert control.ac_pv_inverter(key) is False
    await check(280)
    assert control.ac_pv_inverter(key) is True and control.ac_pv_seen[key]["max_w"] == 280
    # Kept as held AC solar; an old single peak below 200 W no longer counts, one of 400 W does.
    sub = entry.subentries[coordinator.subentry_id]
    hass.config_entries.async_update_subentry(entry, sub, data={k: v for k, v in sub.data.items() if k != "ac_pv_sustained_w"})
    control.ac_pv_seen.clear()
    sub = entry.subentries[coordinator.subentry_id]
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, CONF_SET_AC_PV_SEEN_OLD: 126})
    assert control.ac_pv_inverter(key) is False
    sub = entry.subentries[coordinator.subentry_id]
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, CONF_SET_AC_PV_SEEN_OLD: 400})
    assert control.ac_pv_inverter(key) is True


async def test_ac_solar_must_stand_out_against_what_the_packs_do(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """mix-4000 §2 (14-12): at 4000 W from the packs, 250 W of balance is an error, not AC solar
    (threshold 8 % of the packs' power); the same 250 W with the packs idle is."""
    fake_sets.add("10.0.0.10", "deliver_760", pvacSwitch=1, acCouplingState=32768)
    entry = await _install(hass)
    control = entry.runtime_data.control
    key = next(iter(entry.runtime_data.coordinators))
    coordinator = entry.runtime_data.coordinators[key]
    await _tick(hass)
    control._solar_expected_kw = lambda: 1.0  # type: ignore[method-assign]

    async def check(watts: float, pack_out: float) -> None:
        data = coordinator.data
        report = dataclasses.replace(data.report, ac_pv_power=watts, deliver_power_ac=pack_out, charge_power_ac=0.0)
        coordinator.data = dataclasses.replace(data, report=report)
        control._ac_pv_checked = -1e9
        control._watch_ac_pv(time.monotonic())
        coordinator.data = data

    for _ in range(4):
        await check(250, 4000)
    assert control.ac_pv_seen[key]["max_w"] == 0
    for _ in range(3):
        await check(250, 0)
    assert control.ac_pv_seen[key]["max_w"] == 250


async def test_the_first_sets_power_sensors_go_on_with_a_second_set(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """OPDRACHT-set1-vermogenssensor-uit: started with one set (power per set off by ZEPHYR), a
    second set added: set 1's sensors are on again; one the user turned off stays off."""
    fake_sets.add("10.0.0.10", "deliver_760")
    fake_sets.add("10.0.0.11", "charge_2400", serial=SERIAL_2, electricLevel=20)
    entry = await _install(hass)
    registry = er.async_get(hass)
    assert registry.async_get("sensor.zephyr_set_1_power").disabled_by is er.RegistryEntryDisabler.INTEGRATION
    registry.async_update_entity("sensor.zephyr_set_1_setpoint", disabled_by=er.RegistryEntryDisabler.USER)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "10.0.0.11"})
    await hass.async_block_till_done()
    assert len(entry.subentries) == 2
    for key in ("power", "charge_power", "discharge_power"):
        item = registry.async_get(f"sensor.zephyr_set_1_{key}")
        assert item is not None and item.disabled_by is None, key
    assert registry.async_get("sensor.zephyr_set_1_setpoint").disabled_by is er.RegistryEntryDisabler.USER
    assert registry.async_get("sensor.zephyr_set_2_power").disabled_by is None


async def _two_sets(hass: HomeAssistant, fake_sets: FakeSets) -> config_entries.ConfigEntry[Any]:
    fake_sets.add("10.0.0.10", "deliver_760")
    fake_sets.add("10.0.0.11", "charge_2400", serial=SERIAL_2, electricLevel=20)
    entry = await _install(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "10.0.0.11"})
    await hass.async_block_till_done()
    return entry


def _set_device(hass: HomeAssistant, serial: str) -> dr.DeviceEntry:
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, serial)})
    assert device is not None
    return device


async def test_offgrid_switch_sits_under_the_sets_subentry(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """SPOED set-entiteiten-verdwenen: the off-grid switch is added under its set's subentry, so the
    set's device stays linked to that subentry only."""
    entry = await _two_sets(hass, fake_sets)
    registry = er.async_get(hass)
    for number, serial in ((1, SERIAL_1), (2, SERIAL_2)):
        switch = registry.async_get(f"switch.zephyr_set_{number}_off_grid_socket")
        assert switch is not None and switch.config_subentry_id is not None
        assert _set_device(hass, serial).config_entries_subentries == {entry.entry_id: {switch.config_subentry_id}}


async def test_set_entities_come_back_after_the_offgrid_switch_mixup(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """0.8.671–0.8.674: the switch without subentry linked the set's device to the main entry, and HA
    could drop the set's entities. After a restart they come back with the same entity ids."""
    entry = await _two_sets(hass, fake_sets)
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    before = {e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    # The broken state: switch on the main entry, device on the main entry only (set entities gone).
    switch = registry.async_get("switch.zephyr_set_1_off_grid_socket")
    assert switch is not None and switch.config_subentry_id is not None
    sub = switch.config_subentry_id
    registry.async_update_entity(switch.entity_id, config_subentry_id=None)
    device = _set_device(hass, SERIAL_1)
    devices.async_update_device(device.id, add_config_entry_id=entry.entry_id, add_config_subentry_id=None)
    devices.async_update_device(device.id, remove_config_entry_id=entry.entry_id, remove_config_subentry_id=sub)
    await hass.async_block_till_done()
    assert registry.async_get("sensor.zephyr_set_1_state_of_charge") is None
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    after = {e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert after == before
    assert registry.async_get("switch.zephyr_set_1_off_grid_socket").config_subentry_id == sub  # type: ignore[union-attr]
    assert _set_device(hass, SERIAL_1).config_entries_subentries == {entry.entry_id: {sub}}
    assert hass.states.get("sensor.zephyr_set_1_state_of_charge") is not None


async def test_every_entity_of_a_set_sits_under_that_sets_subentry(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """Every entity on a set's device, on every platform, belongs to that set's subentry; else HA
    links the device to the main entry too and can drop the set's entities (SPOED 18-12)."""
    entry = await _two_sets(hass, fake_sets)
    registry = er.async_get(hass)
    for serial in (SERIAL_1, SERIAL_2):
        device = _set_device(hass, serial)
        subs = device.config_entries_subentries[entry.entry_id]
        assert len(subs) == 1 and None not in subs
        wrong = [
            e.entity_id
            for e in er.async_entries_for_device(registry, device.id, include_disabled_entities=True)
            if e.config_subentry_id not in subs
        ]
        assert wrong == []
