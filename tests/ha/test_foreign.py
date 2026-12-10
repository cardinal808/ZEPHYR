"""Settings that use entities of another Zendure integration: repair issue and diagnostics."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics
from custom_components.zephyr.foreign import ISSUE_ID

from .conftest import FakeSets
from .test_costs import P1
from .test_shadow import _install_with_p1


async def _options(hass: HomeAssistant, entry_id: str, **options: object) -> None:
    result = await hass.config_entries.options.async_init(entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1, **options})
    await hass.async_block_till_done()


async def test_entities_of_another_zendure_integration_are_reported(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    registry = er.async_get(hass)
    other = registry.async_get_or_create("sensor", "zendure_ha", "abc_solar", suggested_object_id="set_solar_power")
    for entity_id in (other.entity_id, "sensor.zendure_2400_solar_input_power", "sensor.inverter_power"):
        hass.states.async_set(entity_id, "100", {"unit_of_measurement": "W", "device_class": "power"})
    entry = await _install_with_p1(hass, fake_sets)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID) is None

    await _options(
        hass, entry.entry_id, solar_power_entities=[other.entity_id, "sensor.zendure_2400_solar_input_power", "sensor.inverter_power"]
    )
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID)
    assert issue is not None and other.entity_id in issue.translation_placeholders["entities"]
    # A name alone is not another integration (OPDRACHT-foreign-zendure-p1-meter).
    assert "sensor.zendure_2400_solar_input_power" not in issue.translation_placeholders["entities"]
    diag = await async_get_config_entry_diagnostics(hass, entry)
    # Audit #8 (B18): numbered, with the integration when the registry knows it.
    names = [f["entity"] for f in diag["foreign_entities"]]
    assert len(names) == 1 and names[0].endswith("(zendure_ha)")
    assert {f["advice"] for f in diag["foreign_entities"]} == {"remove"}
    assert diag["options"]["solar_power_entities"][0] == names[0]
    assert diag["options"]["solar_power_entities"][-1].startswith("sensor#")

    # Only the inverter left (a live setting, no reload): the issue goes away.
    await _options(hass, entry.entry_id, solar_power_entities=["sensor.inverter_power"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_ID) is None


async def test_a_zendure_p1_meter_is_fine_for_the_grid(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """OPDRACHT-foreign-zendure-p1-meter: a Zendure P1 meter reads the smart meter; only a set's own
    sensor does not belong in the P1 setting. A template named after Zendure is the user's own."""
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.zephyr.foreign import foreign_entities

    other = MockConfigEntry(domain="zendure_restapi")
    other.add_to_hass(hass)
    devices = dr.async_get(hass)
    registry = er.async_get(hass)
    meter = devices.async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("zendure_restapi", "p1")}, manufacturer="Zendure", model="Smart Meter P1"
    )
    a_set = devices.async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("zendure_restapi", "set")}, manufacturer="Zendure", model="SolarFlow 2400 AC"
    )
    p1 = registry.async_get_or_create("sensor", "zendure_restapi", "p1_power", suggested_object_id="p1_zendure_api", device_id=meter.id)
    grid = registry.async_get_or_create("sensor", "zendure_restapi", "set_grid", suggested_object_id="set_grid_power", device_id=a_set.id)
    await _install_with_p1(hass, fake_sets)  # before the other P1 sensors: the flow suggests the first
    for entity_id in (p1.entity_id, grid.entity_id, "sensor.p1_zendure_template"):
        hass.states.async_set(entity_id, "300", {"unit_of_measurement": "W", "device_class": "power"})
    assert foreign_entities(hass, {"p1_entity": p1.entity_id}) == []
    assert foreign_entities(hass, {"p1_entity": "sensor.p1_zendure_template"}) == []
    assert [f["entity"] for f in foreign_entities(hass, {"p1_entity": grid.entity_id})] == [grid.entity_id]
    # The set's PV still counts twice in a solar setting.
    pv = registry.async_get_or_create("sensor", "zendure_restapi", "set_pv", suggested_object_id="set_pv_power", device_id=a_set.id)
    assert [f["setting"] for f in foreign_entities(hass, {"solar_power_entities": [pv.entity_id]})] == ["solar_power_entities"]
