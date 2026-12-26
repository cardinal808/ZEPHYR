"""Price sources found in HA and checked against EnergyZero (IDEE-prijsbron-automatisch)."""

from __future__ import annotations

from datetime import UTC, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.price_sources import ISSUE_ALL_IN_BARE, ISSUE_NOT_BARE, async_check

from .conftest import FakeSets
from .test_costs import EZ_URL, _ez, _setup

BARE = "sensor.nordpool_kwh_nl_eur_3_10_0"
WITH_VAT = "sensor.nordpool_kwh_nl_eur_3_10_021"


def _register(hass: HomeAssistant, entity: str, factor: float) -> None:
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", "nordpool", entity, suggested_object_id=entity.split(".", 1)[1])
    start = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)
    raw = [
        {
            "start": start + timedelta(minutes=15 * q),
            "end": start + timedelta(minutes=15 * (q + 1)),
            "value": round((0.08 + 0.002 * (q // 4)) * factor, 5),
        }
        for q in range(96)
    ]
    hass.states.async_set(entity, "0.1", {"raw_today": raw, "raw_tomorrow": [], "unit": "kWh", "currency": "EUR"})


def _reference(aioclient_mock: AiohttpClientMocker) -> None:
    start = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)
    hours = {(start + timedelta(hours=h)).astimezone(UTC): round(0.08 + 0.002 * h, 5) for h in range(24)}
    aioclient_mock.get(EZ_URL, json=_ez(hours))


async def test_sources_are_found_checked_and_one_is_recommended(
    hass: HomeAssistant,
    fake_sets: FakeSets,
    freezer: FrozenDateTimeFactory,
    aioclient_mock: AiohttpClientMocker,
    hass_ws_client: WebSocketGenerator,
) -> None:
    client = await hass_ws_client(hass)
    await _setup(hass, fake_sets, freezer)
    _register(hass, BARE, 1.0)
    _register(hass, WITH_VAT, 1.21)
    reg = er.async_get(hass)
    reg.async_get_or_create("sensor", "tibber", "price", suggested_object_id="tibber_price")
    hass.states.async_set("sensor.tibber_price", "0.27", {"unit_of_measurement": "EUR/kWh"})
    # #807: Frank Energie's first sensor is its price resolution (a setting); its electricity price
    # of now stands for it, not that one or its gas price.
    for object_id, value, unit in (
        ("frank_energie_gebruiker_prijs_resolutie", "15", "min"),
        ("frank_energie_current_gas_price_all_in", "1.31", "€/m³"),
        ("frank_energie_lowest_electricity_price_today", "0.21", "€/kWh"),
        ("frank_energie_current_electricity_price_all_in", "0.29", "€/kWh"),
    ):
        reg.async_get_or_create("sensor", "frank_energie", object_id, suggested_object_id=object_id)
        hass.states.async_set(f"sensor.{object_id}", value, {"unit_of_measurement": unit})
    # A supplier's integration without any price of now: listed with the reason, not selectable.
    reg.async_get_or_create("sensor", "essent", "status", suggested_object_id="essent_status")
    _reference(aioclient_mock)
    await client.send_json_auto_id({"type": "zephyr/price_sources"})
    msg = await client.receive_json()
    assert msg["success"] is True
    found: dict[str, Any] = msg["result"]
    by_entity = {c["entity"]: c for c in found["candidates"]}
    assert by_entity[BARE]["status"] == "bare" and by_entity[BARE]["resolution_minutes"] == 15
    assert by_entity[WITH_VAT]["status"] == "vat"
    assert by_entity["sensor.tibber_price"]["reason"] == "supplier_all_in" and not by_entity["sensor.tibber_price"]["readable"]
    frank = [c for c in found["candidates"] if c.get("integration") == "Frank Energie"]
    assert [c["entity"] for c in frank] == ["sensor.frank_energie_current_electricity_price_all_in"]
    assert frank[0]["reason"] == "supplier_all_in" and frank[0]["selectable"] is True
    assert by_entity["sensor.essent_status"]["reason"] == "supplier_no_price" and not by_entity["sensor.essent_status"].get("selectable")
    assert found["recommended"] == BARE


async def test_a_price_sensor_with_vat_is_turned_bare_by_zephyr(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, aioclient_mock: AiohttpClientMocker
) -> None:
    """OPDRACHT-ui-prijsbron-met-btw-doodlopend: a Nord Pool with VAT is a valid source; ZEPHYR takes
    the VAT off itself (also after a restart). A markup is not turned bare: a repair, as before."""
    from custom_components.zephyr.price_sources import async_load_convert
    from custom_components.zephyr.prices import converts, price_state, set_convert

    entry = await _setup(hass, fake_sets, freezer)
    _register(hass, BARE, 1.0)
    _register(hass, WITH_VAT, 1.21)
    _reference(aioclient_mock)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "price_entity": WITH_VAT})
    await hass.async_block_till_done()
    entry = hass.config_entries.async_get_entry(entry.entry_id)
    found = await async_check(hass, entry)
    assert found is not None and {c["entity"]: c for c in found["candidates"]}[WITH_VAT]["converts"] == "vat"
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_BARE) is None
    assert converts(WITH_VAT) == ("vat", pytest.approx(1.21))
    shown = price_state(hass, WITH_VAT)
    assert shown is not None and float(shown.state) == pytest.approx(0.1 / 1.21, abs=1e-5)
    assert shown.attributes["raw_today"][4]["value"] == pytest.approx(0.082, abs=1e-5)
    # A restart: known again before the first check.
    set_convert(WITH_VAT, None, None)
    undo = await async_load_convert(hass, entry)
    assert converts(WITH_VAT) is not None
    undo()
    # A markup: a repair, used as it is.
    start = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)
    marked = [
        {
            "start": start + timedelta(minutes=15 * q),
            "end": start + timedelta(minutes=15 * (q + 1)),
            "value": 0.08 + 0.002 * (q // 4) + 0.05,
        }
        for q in range(96)
    ]
    hass.states.async_set(WITH_VAT, "0.1", {"raw_today": marked, "raw_tomorrow": [], "unit": "kWh", "currency": "EUR"})
    await async_check(hass, entry)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_BARE)
    assert issue is not None and issue.translation_placeholders == {"entity": WITH_VAT, "reason": "markup", "suggestion": BARE}
    assert converts(WITH_VAT) is None
    hass.config_entries.async_update_entry(entry, options={**entry.options, "price_entity": BARE})
    await hass.async_block_till_done()
    await async_check(hass, hass.config_entries.async_get_entry(entry.entry_id))
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_BARE) is None


async def test_a_price_sensor_marked_all_in_gets_no_repair_issue(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, aioclient_mock: AiohttpClientMocker
) -> None:
    from custom_components.zephyr.prices import converts

    entry = await _setup(hass, fake_sets, freezer)
    _register(hass, BARE, 1.0)
    _register(hass, WITH_VAT, 1.21)
    _reference(aioclient_mock)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "price_entity": WITH_VAT})
    await hass.async_block_till_done()
    await async_check(hass, hass.config_entries.async_get_entry(entry.entry_id))
    assert converts(WITH_VAT) is not None  # with VAT: ZEPHYR takes it off itself
    entry = hass.config_entries.async_get_entry(entry.entry_id)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "price_all_in": True})
    await hass.async_block_till_done()
    await async_check(hass, hass.config_entries.async_get_entry(entry.entry_id))
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_BARE) is None
    assert converts(WITH_VAT) is None  # all-in turns the VAT back itself: not twice


async def test_a_bare_sensor_marked_all_in_gets_its_own_repair_issue(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = await _setup(hass, fake_sets, freezer)
    _register(hass, BARE, 1.0)
    _register(hass, WITH_VAT, 1.21)
    _reference(aioclient_mock)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "price_entity": BARE, "price_all_in": True})
    await hass.async_block_till_done()
    await async_check(hass, hass.config_entries.async_get_entry(entry.entry_id))
    issues = ir.async_get(hass)
    issue = issues.async_get_issue(DOMAIN, ISSUE_ALL_IN_BARE)
    assert issue is not None and issue.translation_placeholders == {"entity": BARE}
    assert issues.async_get_issue(DOMAIN, ISSUE_NOT_BARE) is None
    # OPDRACHT-ui-al-all-in-uitzetten-wordt-niet-opgeslagen: until it is switched off, the bare price
    # is taken as it is, not turned back a second time (margin, energy tax and VAT off).
    from custom_components.zephyr.prices import is_all_in, price_state

    state = price_state(hass, BARE)
    assert not is_all_in(BARE) and state is not None and "all_in_sensor" not in state.attributes
    # A real all-in sensor (here: with VAT) marked all-in: no issue at all.
    entry = hass.config_entries.async_get_entry(entry.entry_id)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "price_entity": WITH_VAT})
    await hass.async_block_till_done()
    await async_check(hass, hass.config_entries.async_get_entry(entry.entry_id))
    assert issues.async_get_issue(DOMAIN, ISSUE_ALL_IN_BARE) is None
    assert issues.async_get_issue(DOMAIN, ISSUE_NOT_BARE) is None
    # Mark off again on the bare sensor: no issue either.
    entry = hass.config_entries.async_get_entry(entry.entry_id)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "price_entity": BARE, "price_all_in": False})
    await hass.async_block_till_done()
    await async_check(hass, hass.config_entries.async_get_entry(entry.entry_id))
    assert issues.async_get_issue(DOMAIN, ISSUE_ALL_IN_BARE) is None


async def test_energyzero_is_read_through_its_action(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, aioclient_mock: AiohttpClientMocker
) -> None:
    from homeassistant.core import ServiceCall, SupportsResponse
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.zephyr.price_sources import async_sources

    entry = await _setup(hass, fake_sets, freezer)
    ez = MockConfigEntry(domain="energyzero", data={})
    ez.add_to_hass(hass)
    registry = er.async_get(hass)
    for key in ("current_market_price", "current_all_in_price", "average_market_price"):
        registry.async_get_or_create("sensor", "energyzero", key, config_entry=ez, suggested_object_id=f"energyzero_{key}")
    start = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)

    async def get_prices(call: ServiceCall) -> dict[str, Any]:
        assert call.data["incl_vat"] is False
        return {
            "prices": [
                {
                    "price": round(0.08 + 0.002 * (q // 4), 5),
                    "start": (start + timedelta(minutes=15 * q)).isoformat(),
                    "end": (start + timedelta(minutes=15 * (q + 1))).isoformat(),
                }
                for q in range(96)
            ]
        }

    hass.services.async_register("energyzero", "get_energy_prices", get_prices, supports_response=SupportsResponse.ONLY)
    _reference(aioclient_mock)
    found = await async_sources(hass, entry)
    ours = [c for c in found["candidates"] if c.get("kind") == "energyzero"]
    assert len(ours) == 1 and ours[0]["entity"] == "sensor.energyzero_current_market_price"
    assert ours[0]["readable"] is True and ours[0]["status"] == "bare" and ours[0]["resolution_minutes"] == 15
    assert found["recommended"] == "sensor.energyzero_current_market_price"


async def test_energyzero_never_stands_for_gas_and_nord_pools_other_sensors_stay_out(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, aioclient_mock: AiohttpClientMocker
) -> None:
    """25-12: with Dutch entity names the gas price came first and was recommended; HA's Nord Pool
    *last updated* was listed as "not supported yet"."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.zephyr.price_sources import async_sources

    entry = await _setup(hass, fake_sets, freezer)
    registry = er.async_get(hass)
    ez = MockConfigEntry(domain="energyzero", data={})
    ez.add_to_hass(hass)
    for uid, name in (
        (f"{ez.entry_id}_today_gas_current_hour_price", "meterkast_gas_market_price_marktprijs_huidig_uur"),
        (f"{ez.entry_id}_today_energy_current_hour_price", "meterkast_stroomprijs_huidig_uur"),
    ):
        registry.async_get_or_create("sensor", "energyzero", uid, config_entry=ez, suggested_object_id=name)
    gas_only = MockConfigEntry(domain="energyzero", data={})
    gas_only.add_to_hass(hass)
    registry.async_get_or_create(
        "sensor", "energyzero", f"{gas_only.entry_id}_today_gas_current_hour_price", config_entry=gas_only, suggested_object_id="gas_prijs"
    )
    np = MockConfigEntry(domain="nordpool", data={})
    np.add_to_hass(hass)
    registry.async_get_or_create(
        "sensor", "nordpool", "NL-last_updated", config_entry=np, suggested_object_id="nord_pool_laatst_bijgewerkt"
    )
    _reference(aioclient_mock)
    found = await async_sources(hass, entry)
    entities = [c["entity"] for c in found["candidates"]]
    assert "sensor.meterkast_stroomprijs_huidig_uur" in entities
    assert not any("gas" in e for e in entities)
    assert "sensor.nord_pool_laatst_bijgewerkt" not in entities


async def test_a_core_nord_pool_sensor_without_its_integration_loaded_says_so(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, aioclient_mock: AiohttpClientMocker
) -> None:
    """25-12: the sensor of HA's own Nord Pool was in the registry, but its action was missing (the
    HACS integration of the same name replaced it): not readable, with the reason."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.zephyr.price_sources import async_sources

    entry = await _setup(hass, fake_sets, freezer)
    np = MockConfigEntry(domain="nordpool", data={"areas": ["NL"], "currency": "EUR"})
    np.add_to_hass(hass)
    sensor = er.async_get(hass).async_get_or_create("sensor", "nordpool", "NL-current_price", config_entry=np).entity_id
    hass.states.async_set(sensor, "0.1", {"unit_of_measurement": "EUR/kWh"})
    _reference(aioclient_mock)
    found = await async_sources(hass, entry)
    item = next(c for c in found["candidates"] if c["entity"] == sensor)
    assert item["readable"] is False and item["reason"] == "nordpool_not_loaded"
