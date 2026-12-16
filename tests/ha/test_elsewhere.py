"""The same set as a device of another integration (scan #6)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics
from custom_components.zephyr.elsewhere import ISSUE_ID, ISSUE_READ_ONLY

from .conftest import FakeSets
from .test_live import _p1, _switch
from .test_shadow import _install_with_p1


def _other_device(hass: HomeAssistant, **kwargs: object) -> tuple[MockConfigEntry, dr.DeviceEntry]:
    other = MockConfigEntry(domain="zendure_ha", title="Zendure")
    other.add_to_hass(hass)
    return other, dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, **kwargs)  # type: ignore[arg-type]


async def _ten_minutes(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(minutes=10, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_in_shadow_mode_only_diagnostics_and_live_is_refused(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    # Shadow mode is meant to run next to another system: no repair, but live waits.
    entry = await _install_with_p1(hass, fake_sets)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    _, device = _other_device(hass, identifiers={("zendure_ha", serial.lower())}, name="SolarFlow 2400 AC")
    await _ten_minutes(hass, freezer)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID) is None
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["sets_elsewhere"] == [{"set": 1, "integration": "zendure_ha", "read_only": False}]
    assert serial not in str(diag["sets_elsewhere"])
    for _ in range(3):
        await _p1(hass, freezer, 300)
    control = entry.runtime_data.control
    assert "set 1 is also in zendure_ha" in control.live_blockers()
    with pytest.raises(HomeAssistantError):
        await _switch(hass, True)
    # Removed from the other integration: live can start.
    dr.async_get(hass).async_remove_device(device.id)
    assert "set 1 is also in zendure_ha" not in control.live_blockers()


async def test_repair_when_it_turns_up_while_live(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    for _ in range(3):
        await _p1(hass, freezer, 300)
    await _switch(hass, True)
    _, device = _other_device(hass, identifiers={("zendure_ha", "abc")}, serial_number=serial)
    await _ten_minutes(hass, freezer)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID)
    assert issue is not None
    assert issue.translation_placeholders == {"sets": "1", "integrations": "zendure_ha"}
    assert serial not in str(issue.translation_placeholders)
    dr.async_get(hass).async_remove_device(device.id)
    await _ten_minutes(hass, freezer)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID) is None


async def test_disabled_integration_and_own_devices_do_not_count(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    elsewhere = entry.runtime_data.elsewhere
    assert elsewhere is not None
    elsewhere.check()
    assert elsewhere.found == []  # ZEPHYR's own set device carries the serial too
    other, _ = _other_device(hass, identifiers={("zendure_ha", serial)})
    _other_device(hass, identifiers={("zendure_ha", "other-set")}, name="Hyper 2000")
    elsewhere.check()
    assert elsewhere.found == [{"set": 1, "integration": "zendure_ha", "read_only": False}]
    await hass.config_entries.async_set_disabled_by(other.entry_id, ConfigEntryDisabler.USER)
    elsewhere.check()
    assert elsewhere.found == []


def test_identifiers_with_three_parts_and_one_config_entry() -> None:
    """HA 2026.12 allows identifiers (domain, id, entry) and has ``config_entry_id``: setup failed (0.8.198)."""
    from types import SimpleNamespace

    from custom_components.zephyr.elsewhere import _domains, _entry_ids, _matches

    device = SimpleNamespace(
        identifiers={("zendure_ha", "EEB4AEXAMPLE001", "entry1"), ("zephyr", "x")},
        serial_number=None,
        name="SolarFlow",
        name_by_user=None,
        config_entry_id="entry1",
        config_entries={"entry1"},
    )
    assert _domains(device) == {"zendure_ha", "zephyr"}  # type: ignore[arg-type]
    assert _matches(device, "eeb4aexample001")  # type: ignore[arg-type]
    assert _entry_ids(device) == ["entry1"]  # type: ignore[arg-type]
    old = SimpleNamespace(config_entries={"a"})
    assert _entry_ids(old) == ["a"]  # type: ignore[arg-type]


# Issue #457: the Zendure integration that only reads (Operation off).


def _operation(hass: HomeAssistant, other: MockConfigEntry, state: str) -> str:
    entity = er.async_get(hass).async_get_or_create(
        "select",
        "zendure_ha",
        "manager-operation",
        config_entry=other,
        translation_key="operation",
        suggested_object_id="zendure_manager_operation",
    )
    hass.states.async_set(entity.entity_id, state)
    return entity.entity_id


async def test_zendure_ha_with_operation_off_allows_live_with_a_warning(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """Issue #457; OPDRACHT-melding-alleen-lezen-elke-herstart: no repair, one notification per set,
    not again after a reload; the blocking repair stays in shadow mode and over a reload."""
    from homeassistant.components import persistent_notification

    from custom_components.zephyr.elsewhere import NOTIFY_ID

    entry = await _install_with_p1(hass, fake_sets)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    other, _ = _other_device(hass, identifiers={("zendure_ha", serial.lower())})
    select = _operation(hass, other, "off")
    await _ten_minutes(hass, freezer)
    for _ in range(3):
        await _p1(hass, freezer, 300)
    control = entry.runtime_data.control
    assert not [b for b in control.live_blockers(fresh=True) if "zendure_ha" in b]
    await _switch(hass, True)
    assert not control.shadow
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, ISSUE_READ_ONLY) is None
    assert issues.async_get_issue(DOMAIN, ISSUE_ID) is None
    notes = persistent_notification._async_get_or_create_notifications(hass)
    assert NOTIFY_ID in notes
    elsewhere = entry.runtime_data.elsewhere
    assert len(elsewhere.read_only_notified) == 1 and serial not in str(elsewhere.read_only_notified)
    persistent_notification.async_dismiss(hass, NOTIFY_ID)
    elsewhere.check()
    assert NOTIFY_ID not in persistent_notification._async_get_or_create_notifications(hass)  # once

    # A reload (as after a restart): still known, no notification again.
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.elsewhere.check()
    assert entry.runtime_data.elsewhere.read_only_notified == elsewhere.read_only_notified
    assert NOTIFY_ID not in persistent_notification._async_get_or_create_notifications(hass)
    control = entry.runtime_data.control
    if control.shadow:
        await _switch(hass, True)
    assert not control.shadow

    # Operation leaves off while live: a repair and back to shadow mode at once.
    hass.states.async_set(select, "smart_matching")
    await hass.async_block_till_done()
    assert control.shadow
    assert issues.async_get_issue(DOMAIN, ISSUE_ID) is not None
    # It stays in shadow mode and over a reload (HA keeps an *Ignore*) ...
    entry.runtime_data.elsewhere.check()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, ISSUE_ID) is not None
    # ... until the cause is gone.
    hass.states.async_set(select, "off")
    await hass.async_block_till_done()
    entry.runtime_data.elsewhere.check()
    assert issues.async_get_issue(DOMAIN, ISSUE_ID) is None


async def test_zendure_ha_controlling_still_blocks_live(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    other, _ = _other_device(hass, identifiers={("zendure_ha", serial.lower())})
    _operation(hass, other, "smart_matching")
    await _ten_minutes(hass, freezer)
    assert "set 1 is also in zendure_ha" in entry.runtime_data.control.live_blockers(fresh=True)


async def test_zendure_ha_without_an_operation_select_blocks_live(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    _other_device(hass, identifiers={("zendure_ha", serial.lower())})
    await _ten_minutes(hass, freezer)
    assert "set 1 is also in zendure_ha" in entry.runtime_data.control.live_blockers(fresh=True)


async def test_the_readers_power_off_at_the_start_is_rewritten_not_a_second_controller(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    other, _ = _other_device(hass, identifiers={("zendure_ha", serial.lower())})
    _operation(hass, other, "off")
    control = entry.runtime_data.control
    control.runtime.elsewhere.check()
    await _p1(hass, freezer, 300)
    await _switch(hass, True)
    for _ in range(3):
        await _p1(hass, freezer, 300)
    answer = fake_sets.answers["10.0.0.10"]
    assert answer["properties"]["outputLimit"] > 0
    # The Zendure integration starts and sets 0/0 once.
    for i in range(6):
        if i == 0:
            answer["properties"].update({"outputLimit": 0, "inputLimit": 0})
        answer["timestamp"] = 1795800000 + i
        freezer.tick(timedelta(seconds=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        await _p1(hass, freezer, 300)
        if any(e.get("event") == "restart_rewrite" for e in control.log):
            written = fake_sets.writes[-1][1]
            answer["properties"].update({k: written[k] for k in ("inputLimit", "outputLimit") if k in written})
    rewrites = [e for e in control.log if e.get("event") == "restart_rewrite"]
    assert rewrites and rewrites[0]["why"] == "reader_power_off"
    assert not control.shadow


async def test_a_confirmed_reader_allows_live_and_a_second_controller_drops_it(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client
) -> None:
    # OPDRACHT-andere-integratie-alleen-lezen §3.1/§3.2: another integration the user confirms as
    # reader, per integration for all its sets.
    entry = await _install_with_p1(hass, fake_sets)
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    other = MockConfigEntry(domain="other_zendure", title="Other")
    other.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, identifiers={("other_zendure", coordinator.serial)})
    elsewhere = entry.runtime_data.elsewhere
    assert elsewhere is not None
    elsewhere.check()
    control = entry.runtime_data.control
    assert "set 1 is also in other_zendure" in control.live_blockers()
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "zephyr/elsewhere"})
    assert (await client.receive_json())["result"] == {
        "integrations": [{"integration": "other_zendure", "title": "other_zendure", "sets": [1], "read_only": False, "acked": False}]
    }
    await client.send_json({"id": 2, "type": "zephyr/elsewhere/ack", "integration": "nope", "read_only": True})
    assert not (await client.receive_json())["success"]
    await client.send_json({"id": 3, "type": "zephyr/elsewhere/ack", "integration": "other_zendure", "read_only": True})
    reply = await client.receive_json()
    assert reply["success"]
    assert reply["result"]["integrations"][0] == {
        "integration": "other_zendure",
        "title": "other_zendure",
        "sets": [1],
        "read_only": True,
        "acked": True,
    }
    assert "set 1 is also in other_zendure" not in control.live_blockers()
    assert elsewhere.readers(1)
    # A second controller after all (live): the confirmation lapses, the integration blocks again.
    for _ in range(3):
        await _p1(hass, freezer, 300)
    await _switch(hass, True)
    assert not control.shadow
    await control._stop_for_second_controller()
    assert elsewhere.acked == set()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "second_controller")
    assert issue is not None and issue.translation_key == "second_controller_ack"
    assert issue.translation_placeholders == {"integrations": "other_zendure"}
    assert "set 1 is also in other_zendure" in control.live_blockers()


async def test_withdrawing_while_live_goes_back_to_shadow(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    other = MockConfigEntry(domain="other_zendure", title="Other")
    other.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, identifiers={("other_zendure", coordinator.serial)})
    elsewhere = entry.runtime_data.elsewhere
    assert elsewhere is not None
    elsewhere.check()
    assert elsewhere.ack("other_zendure", True)
    for _ in range(3):
        await _p1(hass, freezer, 300)
    await _switch(hass, True)
    control = entry.runtime_data.control
    assert not control.shadow
    assert elsewhere.ack("other_zendure", False)
    await hass.async_block_till_done()
    assert control.shadow


async def test_the_repair_confirms_the_integration_reads_only(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    from custom_components.zephyr.repairs import async_create_fix_flow

    entry = await _install_with_p1(hass, fake_sets)
    for _ in range(3):
        await _p1(hass, freezer, 300)
    await _switch(hass, True)
    serial = next(iter(entry.runtime_data.coordinators.values())).serial
    _other_device(hass, identifiers={("zendure_ha", "abc")}, serial_number=serial)
    await _ten_minutes(hass, freezer)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID)
    assert issue is not None and issue.is_fixable and issue.data == {"integrations": "zendure_ha", "sets": "1"}
    flow = await async_create_fix_flow(hass, ISSUE_ID, issue.data)
    flow.hass = hass
    form = await flow.async_step_init()
    assert form["step_id"] == "confirm"
    done = await flow.async_step_confirm({})
    assert done["type"] == "create_entry"
    elsewhere = entry.runtime_data.elsewhere
    assert elsewhere is not None and elsewhere.acked == {"zendure_ha"}
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID) is None
