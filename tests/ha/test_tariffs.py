"""Central tariff table in Home Assistant (P4): supplier choice, own values, meta.json and sha256."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
from datetime import date, datetime, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.tariff_provider import (
    ISSUE_BE_VALUES,
    ISSUE_CERTIFICATES,
    ISSUE_COUNTRY,
    ISSUE_FIXED_FEE,
    ISSUE_GRID_AREA,
    ISSUE_MISSING,
    META_URL,
    SHIPPED,
    TABLE_URL,
    TariffProvider,
)

from .conftest import FakeSets
from .test_costs import _run, _setup

REAL_FETCH = TariffProvider.async_fetch


@pytest.fixture(autouse=True)
def _a_stable_release() -> Any:
    """These tests are about a stable release; the manifest on main is a beta after a nightly."""
    from unittest.mock import patch

    async def stable(_hass: HomeAssistant) -> str:
        return "2026.12.3"

    with patch("custom_components.zephyr.tariff_provider.async_own_version", stable):
        yield


def _shipped() -> dict[str, Any]:
    return copy.deepcopy(json.loads(SHIPPED.read_text(encoding="utf-8")))


def _publish(aioclient_mock: AiohttpClientMocker, data: dict[str, Any], sha: str | None = None) -> str:
    body = json.dumps(data, separators=(",", ":")).encode()
    digest = hashlib.sha256(body).hexdigest()
    aioclient_mock.get(META_URL, text=json.dumps({"format": 2, "sha256": sha or digest, "core_version": "0.7.0"}))
    aioclient_mock.get(TABLE_URL, content=body)
    return digest


def _drop(provider: Any, supplier: str, field: str) -> None:
    """Take ``field`` out of every period of ``supplier`` in the provider's table (core 0.20, table
    2026-12-29: every Dutch supplier has an amount, at least an indication; the tests of what
    happens without one need a supplier without it)."""
    import copy

    data = copy.deepcopy(provider.table.data)
    for contract in data["suppliers"][supplier]["contracts"].values():
        for period in contract["periods"]:
            period.pop(field, None)
    provider.table = dataclasses.replace(provider.table, data=data)
    provider._cache.clear()


async def _supplier_options(hass: HomeAssistant, entry: Any) -> list[str]:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    key = next(k for k in result["data_schema"].schema if k == "tariff_supplier")
    values = [o["value"] for o in result["data_schema"].schema[key].config["options"]]
    hass.config_entries.options.async_abort(result["flow_id"])
    return values


async def test_all_suppliers_are_offered(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _setup(hass, fake_sets, freezer)
    offered = await _supplier_options(hass, entry)
    assert offered[0] == "own" and {"tibber", "zonneplan", "frank_energie"} <= set(offered)


async def test_supplier_from_table_and_own_override(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    # The setup fills in an own import margin (0.0165): it wins over Tibber's value in the table.
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="tibber")
    await _run(hass, freezer, 10)
    await _run(hass, freezer, 900)
    record = entry.runtime_data.costs.current[-1]
    provider = entry.runtime_data.tariffs
    assert provider is not None
    own = provider.tariffs_for(freezer().date())
    assert own.markup_import == 0.0165
    assert record["buy"] == pytest.approx((0.10 + 0.0165 + own.energy_tax) * 1.21, abs=1e-5)
    assert "Tibber" in hass.states.get("sensor.zephyr_costs_today").attributes["tariffs"]
    # Emptied: the table's value (stated incl. VAT there).
    provider.apply_options({"tariff_supplier": "tibber"})
    day = date(2026, 12, 1)  # Tibber is in the table from 30-11-2026
    assert provider.tariffs_for(day).markup_import == pytest.approx(0.018 / 1.21)
    assert provider.field_info(day)["markup_import"]["value"] == 0.018


async def test_missing_export_margin_raises_a_repair(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="eneco")
    _drop(entry.runtime_data.tariffs, "eneco", "markup_export")
    entry.runtime_data.tariffs.apply_options({"tariff_supplier": "eneco"})  # type: ignore[union-attr]
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MISSING)
    assert issue is not None and issue.translation_placeholders == {"supplier": "Eneco", "fields": "export margin"}
    entry.runtime_data.tariffs.apply_options({"tariff_supplier": "eneco", "tariff_markup_export": -0.02})  # type: ignore[union-attr]
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MISSING) is None


async def test_an_amount_per_customer_asks_for_the_own_amount(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """Core 0.25: NextEnergy charges each customer its own fees; ZEPHYR calculates with the amount for
    new customers and asks for the own amount per field, until it is filled in."""
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="nextenergy")
    provider = entry.runtime_data.tariffs
    assert provider is not None
    freezer.move_to("2027-03-01T12:00:00+00:00")
    provider.apply_options({"tariff_supplier": "nextenergy"})
    got = provider.tariffs_for(date(2027, 3, 1))
    assert got.per_customer == ("markup_import", "markup_export")
    assert got.markup_import == pytest.approx(0.021 / 1.21, abs=1e-6)
    assert provider.field_info(date(2027, 3, 1))["markup_import"]["per_customer"] is True
    registry = ir.async_get(hass)
    issue = registry.async_get_issue(DOMAIN, "tariff_per_customer_markup_import")
    assert issue is not None and issue.translation_placeholders == {"supplier": "NextEnergy", "amount": "0.01736"}
    assert registry.async_get_issue(DOMAIN, "tariff_per_customer_markup_export") is not None
    # The own purchase fee filled in: that notice goes, the one for the feed-in stays.
    provider.apply_options({"tariff_supplier": "nextenergy", "tariff_markup_import": 0.018099})
    assert provider.tariffs_for(date(2027, 3, 1)).per_customer == ("markup_export",)
    assert provider.tariffs_for(date(2027, 3, 1)).markup_import == pytest.approx(0.018099)  # the own amount counts
    assert provider.ignored_own == []
    assert registry.async_get_issue(DOMAIN, "tariff_per_customer_markup_import") is None
    assert registry.async_get_issue(DOMAIN, "tariff_per_customer_markup_export") is not None
    provider.apply_options({"tariff_supplier": "nextenergy", "tariff_markup_import": 0.018099, "tariff_markup_export": -0.00827})
    assert registry.async_get_issue(DOMAIN, "tariff_per_customer_markup_export") is None
    # Another supplier: no notice.
    provider.apply_options({"tariff_supplier": "tibber"})
    assert registry.async_get_issue(DOMAIN, "tariff_per_customer_markup_import") is None


async def test_an_indicative_value_counts_and_is_marked(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """Core 0.19: an export margin from comparison sites counts, is not missing, and is marked."""
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="oxxio")
    provider = entry.runtime_data.tariffs
    assert provider is not None
    day = date(2026, 12, 20)  # the indication is in the table from this day
    got = provider.tariffs_for(day)
    assert got.estimated == ("markup_export",) and got.markup_export == -0.0224 and "markup_export" not in got.missing
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MISSING) is None
    info = provider.field_info(day)["markup_export"]
    assert info["indicative"] is True and len(info["indicative_sources"]) >= 2 and info["verified"] is False
    freezer.move_to("2026-12-20T12:00:00+00:00")
    await _run(hass, freezer, 900)
    assert hass.states.get("sensor.zephyr_costs_today").attributes["tariffs_estimated"] == ["markup_export"]
    # An own amount replaces the indication.
    provider.apply_options({"tariff_supplier": "oxxio", "tariff_markup_export": -0.02})
    assert provider.tariffs_for(day).estimated == ()


async def test_a_belgian_supplier_needs_the_grid_area(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """Core 0.12: Belgian prices with the grid area; without it a notice and no prices."""
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="eneco_be", tariff_country="BE")
    tariffs = entry.runtime_data.tariffs
    assert tariffs is not None
    assert tariffs.tariffs_for(dt_util.now().date()).missing == ("grid_area",)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_GRID_AREA)
    assert issue is not None and issue.translation_placeholders == {"supplier": "Eneco (Zon & Wind Dynamisch)"}
    tariffs.apply_options(
        {"tariff_supplier": "eneco_be", "tariff_country": "BE", "tariff_region": "VL", "tariff_grid_area": "fluvius_west"}
    )
    got = tariffs.tariffs_for(dt_util.now().date())
    assert got.country == "BE" and got.vat == 6.0 and got.grid_area == "fluvius_west"
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_GRID_AREA) is None
    # A fixed contract in Belgium: no rules yet.
    tariffs.apply_options({"tariff_supplier": "fixed", "tariff_country": "BE", "tariff_fixed_supply": 0.3})
    assert tariffs.tariffs_for(dt_util.now().date()).missing == ("country",)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_COUNTRY) is not None
    # Core 0.17: a supplier with a variable contract only: the same notice, not a missing field.
    tariffs.apply_options(
        {
            "tariff_supplier": "ecopower_groene_burgerstroom",
            "tariff_country": "BE",
            "tariff_region": "VL",
            "tariff_grid_area": "fluvius_west",
        }
    )
    assert tariffs.tariffs_for(dt_util.now().date()).missing == ("country",)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_COUNTRY) is not None
    # Own tariffs in Belgium: Belgian rules.
    tariffs.apply_options({"tariff_supplier": "own", "tariff_country": "BE", "tariff_grid_area": "fluvius_west"})
    assert tariffs.tariffs_for(dt_util.now().date()).country == "BE"
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_COUNTRY) is None


async def test_a_belgian_own_contract_with_a_fixed_price_for_use(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """28-12 (VERZOEK-zephyr-eigen-contract-be): a fixed energy price for use, the injection on
    Belpex: the buy price is the same at every market price, the sell price follows Belpex."""
    be = {"tariff_country": "BE", "tariff_region": "VL", "tariff_grid_area": "fluvius_west"}
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="own", **be)
    tariffs = entry.runtime_data.tariffs
    assert tariffs is not None
    tariffs.apply_options(
        {
            "tariff_supplier": "own",
            **be,
            "tariff_fixed_import": True,
            "tariff_markup_import": 0.12,
            "tariff_certificates_kwh": 0.015,
            "tariff_factor_export": 0.9,
            "tariff_markup_export": -0.01,
            "tariff_fixed_per_day": 0.25,
        }
    )
    got = tariffs.tariffs_for(dt_util.now().date())
    assert got.country == "BE" and got.missing == ()
    start = dt_util.now()
    assert got.buy(0.05, start) == pytest.approx(got.buy(0.30, start))  # no Belpex in it
    low, high = got.sell(0.05, start)[0], got.sell(0.30, start)[0]
    assert high - low == pytest.approx(0.9 * 0.25, abs=1e-6)  # the injection follows Belpex
    # Without the switch: Belpex in the price for use again (own: factor 1).
    tariffs.apply_options({"tariff_supplier": "own", **be, "tariff_markup_import": 0.12, "tariff_certificates_kwh": 0.015})
    again = tariffs.tariffs_for(dt_util.now().date())
    assert again.buy(0.30, start) > again.buy(0.05, start)


async def test_belgian_notices_for_what_the_table_lacks(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """Core 0.13: certificates counted as 0, no fixed fee, a supplier without amounts."""
    be = {"tariff_country": "BE", "tariff_region": "VL", "tariff_grid_area": "fluvius_west"}
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="totalenergies", tariff_fixed_month=0.0, **be)
    tariffs = entry.runtime_data.tariffs
    assert tariffs is not None
    _drop(tariffs, "totalenergies", "certificates_kwh")
    tariffs.apply_options({"tariff_supplier": "totalenergies", "tariff_fixed_month": 0.0, **be})
    reg = ir.async_get(hass)
    got = tariffs.tariffs_for(dt_util.now().date())
    assert got.country == "BE" and "certificates_kwh" in got.missing
    assert reg.async_get_issue(DOMAIN, ISSUE_CERTIFICATES) is not None
    assert reg.async_get_issue(DOMAIN, ISSUE_MISSING) is not None  # markup_export
    tariffs.apply_options({"tariff_supplier": "totalenergies", "tariff_certificates_kwh": 0.015, "tariff_markup_export": -0.01, **be})
    assert tariffs.tariffs_for(dt_util.now().date()).certificates_kwh == 0.015
    assert reg.async_get_issue(DOMAIN, ISSUE_CERTIFICATES) is None and reg.async_get_issue(DOMAIN, ISSUE_MISSING) is None
    # A supplier without amounts in the table yet: no prices, a notice.
    tariffs.apply_options({"tariff_supplier": "mega_be", **be})
    assert tariffs.tariffs_for(dt_util.now().date()).missing == ("supplier_values",)
    assert reg.async_get_issue(DOMAIN, ISSUE_BE_VALUES) is not None
    assert reg.async_get_issue(DOMAIN, ISSUE_FIXED_FEE) is None
    tariffs.apply_options({"tariff_supplier": "eneco_be", **be})
    assert reg.async_get_issue(DOMAIN, ISSUE_BE_VALUES) is None


async def test_fetch_only_when_meta_changed(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    provider = TariffProvider(hass, "test", {"tariff_supplier": "tibber"})
    await provider.async_start()
    assert provider.origin == "bundled"
    newer = _shipped()
    newer["updated"] = "2099-01-01"
    digest = _publish(aioclient_mock, newer)
    assert await REAL_FETCH(provider)
    assert provider.origin == "downloaded" and provider.table is not None and provider.table.updated.year == 2099
    assert provider.last_good_sha == digest and provider.diagnostics()["last_error"] is None
    calls = aioclient_mock.call_count
    assert await REAL_FETCH(provider)  # same sha256: only meta.json
    assert aioclient_mock.call_count == calls + 1
    # A restart keeps the last good table.
    again = TariffProvider(hass, "test", {"tariff_supplier": "tibber"})
    await again.async_start()
    assert again.origin == "last_good" and again.table is not None and again.table.updated.year == 2099


async def test_bad_download_keeps_the_table(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    provider = TariffProvider(hass, "test", {})
    await provider.async_start()
    _publish(aioclient_mock, _shipped(), sha="0" * 64)
    assert not await REAL_FETCH(provider)
    assert provider.origin == "bundled" and "sha256" in str(provider.last_error)
    aioclient_mock.clear_requests()
    broken = _shipped()
    broken["format"] = 3
    _publish(aioclient_mock, broken)
    assert not await REAL_FETCH(provider)
    assert provider.origin == "bundled" and provider.rejected


async def test_old_stored_table_does_not_block_the_start(hass: HomeAssistant, hass_storage: dict[str, Any]) -> None:
    """0.8.148: the store of the old table (version 1, format 1) must not stop ZEPHYR from loading."""
    hass_storage["zephyr.test.tariff_table"] = {
        "version": 1,
        "minor_version": 1,
        "key": "zephyr.test.tariff_table",
        "data": {"fetched_at": "2026-11-25T00:00:00+00:00", "supplier": "zonneplan", "data": {"format": 1}},
    }
    provider = TariffProvider(hass, "test", {"tariff_supplier": "tibber"})
    await provider.async_start()
    assert provider.origin == "bundled" and provider.table is not None
    await hass.async_block_till_done()
    assert "zephyr.test.tariff_table" not in hass_storage


async def test_a_table_that_needs_a_newer_core_raises_a_repair(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Core 0.10: a table with a higher ``min_core`` is not used; a repair asks to update until a table fits again."""
    from custom_components.zephyr.tariff_provider import ISSUE_CORE

    provider = TariffProvider(hass, "test", {"tariff_supplier": "tibber"})
    await provider.async_start()
    newer = _shipped()
    newer["min_core"] = "99.0.0"
    _publish(aioclient_mock, newer)
    assert not await REAL_FETCH(provider)
    assert provider.origin == "bundled" and provider.needs_core == "99.0.0"
    # VERZOEK-zephyr-twee-kanalen 3: no newer ZEPHYR offered yet: no repair, only the log.
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_CORE) is None
    hass.states.async_set(
        "update.zephyr_update",
        "on",
        {
            "installed_version": "2026.12.2",
            "latest_version": "2027.1.0",
            "release_url": "https://github.com/cardinal808/ZEPHYR/releases/2027.1.0",
        },
    )
    provider._update_core_issue()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_CORE)
    assert issue is not None and issue.translation_placeholders == {"needs_core": "99.0.0"}
    assert provider.diagnostics()["newer_release"] == "2027.1.0"
    aioclient_mock.clear_requests()
    fits = _shipped()
    fits["updated"] = "2099-01-01"
    _publish(aioclient_mock, fits)
    assert await REAL_FETCH(provider)
    assert provider.needs_core is None and ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_CORE) is None


async def test_supplier_without_import_margin_asks_for_it(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _setup(hass, fake_sets, freezer)
    provider = entry.runtime_data.tariffs
    provider.apply_options({"tariff_supplier": "greenchoice"})
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MISSING)
    assert issue is not None and "import margin" in issue.translation_placeholders["fields"]
    provider.apply_options({"tariff_supplier": "greenchoice", "tariff_markup_import": 0.02, "tariff_markup_export": 0.0})
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MISSING) is None


async def test_fixed_contract(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """V18: own amounts as on the tariff sheet (incl. VAT); energy tax, VAT and net metering from the table."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    entry = await _setup(hass, fake_sets, freezer)
    assert "fixed" in await _supplier_options(hass, entry)
    provider = entry.runtime_data.tariffs
    options = {
        "tariff_supplier": "fixed",
        "tariff_fixed_supply": 0.121,
        "tariff_fixed_supply_offpeak": 0.0968,
        "tariff_fixed_feed_in": 0.05,
        "tariff_fixed_feed_in_cost": 0.0242,
    }
    provider.apply_options(options)
    tz = ZoneInfo("Europe/Amsterdam")
    noon = datetime(2026, 12, 1, 12, 0, tzinfo=tz)
    rates = provider.tariffs_for(noon.date())
    assert rates.buy(0.30, noon) == pytest.approx((0.10 + 0.09161) * 1.21)  # the market does not matter
    assert rates.buy(0.30, datetime(2026, 12, 1, 23, 30, tzinfo=tz)) == pytest.approx((0.08 + 0.09161) * 1.21)
    sell, part = rates.sell(0.30, noon)
    assert sell == pytest.approx((0.10 + 0.09161) * 1.21 - 0.02 * 1.21)  # within net metering (2026)
    assert sell - part == pytest.approx(0.05 - 0.02 * 1.21)
    later = provider.tariffs_for(date(2027, 1, 5))
    sell_2027, part_2027 = later.sell(0.30, datetime(2027, 1, 5, 12, 0, tzinfo=tz))
    assert sell_2027 == pytest.approx(0.05 - 0.02 * 1.21) and part_2027 == 0.0
    # Off-peak from 21:00
    provider.apply_options({**options, "tariff_offpeak_from": "21"})
    assert provider.tariffs_for(noon.date()).buy(0.0, datetime(2026, 12, 1, 21, 30, tzinfo=tz)) == pytest.approx((0.08 + 0.09161) * 1.21)
    # Without a feed-in: a repair asks for it.
    provider.apply_options({k: v for k, v in options.items() if k != "tariff_fixed_feed_in"})
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MISSING)
    assert issue is not None and issue.translation_placeholders["fields"] == "feed-in rate"


async def test_public_holidays_off_peak_with_a_fixed_contract(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """A fixed contract with an off-peak rate: Christmas Day 2026 (a Friday) off-peak all day when
    the user counts holidays, from the Dutch list or from a Workday sensor (``workday.check_date``)."""
    from zoneinfo import ZoneInfo

    from homeassistant.core import ServiceCall, SupportsResponse

    entry = await _setup(hass, fake_sets, freezer)
    provider = entry.runtime_data.tariffs
    options = {
        "tariff_supplier": "fixed",
        "tariff_fixed_supply": 0.121,
        "tariff_fixed_supply_offpeak": 0.0968,
        "tariff_fixed_feed_in": 0.05,
    }
    tz = ZoneInfo("Europe/Amsterdam")
    christmas = datetime(2026, 12, 25, 12, 0, tzinfo=tz)
    normal, offpeak = (0.10 + 0.09161) * 1.21, (0.08 + 0.09161) * 1.21
    provider.apply_options(options)
    assert provider.tariffs_for(christmas.date()).buy(0.0, christmas) == pytest.approx(normal)  # as before
    provider.apply_options({**options, "tariff_offpeak_holidays": "holidays_nl"})
    assert provider.tariffs_for(christmas.date()).buy(0.0, christmas) == pytest.approx(offpeak)
    assert provider.tariffs_for(date(2026, 12, 24)).buy(0.0, datetime(2026, 12, 24, 12, 0, tzinfo=tz)) == pytest.approx(normal)

    # A Workday sensor: ZEPHYR asks it about today and the days ahead.
    asked: list[str] = []

    async def check_date(call: ServiceCall) -> dict:
        asked.append(call.data["check_date"])
        return {"binary_sensor.workday_sensor": {"workday": call.data["check_date"] not in ("2026-12-25", "2026-12-26")}}

    hass.services.async_register("workday", "check_date", check_date, supports_response=SupportsResponse.ONLY)
    freezer.move_to("2026-12-24T09:00:00+00:00")
    provider.apply_options({**options, "tariff_offpeak_holidays": "workday", "tariff_workday_entity": "binary_sensor.workday_sensor"})
    await hass.async_block_till_done()
    assert asked[0] == "2026-12-24" and len(asked) == 9
    assert provider.tariffs_for(christmas.date()).buy(0.0, christmas) == pytest.approx(offpeak)
    assert provider.tariffs_for(date(2026, 12, 28)).buy(0.0, datetime(2026, 12, 28, 12, 0, tzinfo=tz)) == pytest.approx(normal)
    # With a dynamic contract the sensor is not asked (the off-peak rate is a fixed contract's).
    asked.clear()
    provider.apply_options({"tariff_supplier": "tibber", "tariff_offpeak_holidays": "off"})
    provider.apply_options(
        {"tariff_supplier": "tibber", "tariff_offpeak_holidays": "workday", "tariff_workday_entity": "binary_sensor.workday_sensor"}
    )
    await hass.async_block_till_done()
    assert asked == []


async def test_supplier_from_the_table_ignores_own_amounts_it_knows(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """OPDRACHT-eigen-tarieven-apart: an own margin kept from before does not silently stay in force."""
    entry = await _setup(hass, fake_sets, freezer)
    provider = entry.runtime_data.tariffs
    assert provider is not None
    day = date(2026, 12, 1)
    options = {"tariff_supplier": "tibber", "tariff_markup_import": 0.05}
    provider.apply_options(options)
    assert provider.tariffs_for(day).markup_import == pytest.approx(0.018 / 1.21)  # the table, not 0.05
    assert provider.ignored_own == ["markup_import"]
    # Own tariffs: the own amount counts again; nothing was wiped.
    provider.apply_options({**options, "tariff_supplier": "own"})
    assert provider.tariffs_for(day).markup_import == pytest.approx(0.05)
    assert provider.user == {"markup_import": 0.05}
    provider.apply_options(options)
    assert provider.tariffs_for(day).markup_import == pytest.approx(0.018 / 1.21)


async def test_own_amount_counts_where_the_table_has_none(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    entry = await _setup(hass, fake_sets, freezer)
    provider = entry.runtime_data.tariffs
    assert provider is not None
    day = date(2026, 12, 1)
    _drop(provider, "eneco", "markup_export")
    provider.apply_options({"tariff_supplier": "eneco", "tariff_markup_export": -0.02})
    assert provider.field_info(day)["markup_export"] is None or provider.field_info(day)["markup_export"]["value"] is None
    assert provider.tariffs_for(day).markup_export == pytest.approx(-0.02)
    assert "markup_export" not in provider.ignored_own


async def test_settings_say_own_amounts_are_kept(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    from custom_components.zephyr.websocket_api import settings_view

    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="tibber")
    view = settings_view(hass, entry)
    assert view["tariffs_own_kept"] is True and "own_not_counted" in view


async def test_own_amount_notice_is_logged_once(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, caplog: pytest.LogCaptureFixture
) -> None:
    """The notice that an own amount no longer counts comes once per supplier and field, also after a reload."""
    entry = await _setup(hass, fake_sets, freezer)
    provider = entry.runtime_data.tariffs
    options = {"tariff_supplier": "tibber", "tariff_markup_import": 0.05}
    provider.apply_options(options)
    day = date(2026, 12, 1)
    for _ in range(3):
        provider.tariffs_for(day)
    await hass.async_block_till_done()
    assert caplog.text.count("no longer count") == 1
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    provider = entry.runtime_data.tariffs
    provider.apply_options(options)
    provider.tariffs_for(day)
    assert caplog.text.count("no longer count") == 1
    assert provider.ignored_own == ["markup_import"]  # the diagnostics still show it


async def test_solar_bonus_cap_per_delivery_year(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """VERZOEK-zephyr-kern-0.14-zonnebonus: Budget Thuis 2027. Without the contract start a repair;
    with it the export since the start of the delivery year counts, and at the cap the bonus is 0."""
    from custom_components.zephyr.tariff_provider import ISSUE_CONTRACT_START

    entry = await _setup(hass, fake_sets, freezer)
    freezer.move_to("2027-01-05T11:00:00+00:00")
    provider = entry.runtime_data.tariffs
    assert provider is not None
    issues = ir.async_get(hass)
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02})
    assert issues.async_get_issue(DOMAIN, ISSUE_CONTRACT_START) is not None
    status = provider.bonus_status()
    assert status is not None and status["kwh_year"] == 5000 and status["counted_from"] is None and status["battery"] is False
    today = dt_util.now().date()
    noon = dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0)
    assert provider.tariffs_for(today).sell(0.10, noon)[0] == pytest.approx(0.13)  # no start: the bonus counts

    costs = entry.runtime_data.costs
    costs.days.update({"2026-12-20": {"export_kwh": 900.0}, "2027-01-02": {"export_kwh": 1200.0}, "2027-01-04": {"export_kwh": 300.0}})
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02, "tariff_contract_start": "2026-03-15"})
    assert issues.async_get_issue(DOMAIN, ISSUE_CONTRACT_START) is None
    status = provider.bonus_status()
    assert status is not None and status["counted_from"] == "2027-01-01" and status["used_kwh"] == pytest.approx(1500.0)
    assert provider.tariffs_for(today).sell(0.10, noon)[0] == pytest.approx(0.13)
    costs.days["2027-01-04"]["export_kwh"] = 3800.0
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02, "tariff_contract_start": "2026-03-15"})
    assert provider.tariffs_for(today).sell(0.10, noon)[0] == pytest.approx(0.10)  # 5,000 kWh reached
    # The planner: with 4,900 kWh used, the quarters after another 100 kWh of solar export get no bonus.
    from custom_components.zephyr.core.forecast_plan import QUARTER, HorizonSlot

    costs.days["2027-01-04"]["export_kwh"] = 3700.0
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02, "tariff_contract_start": "2026-03-15"})
    assert provider.tariffs_for(today).bonus_used_kwh == pytest.approx(4900.0)
    first = dt_util.as_utc(noon)
    slots = [HorizonSlot(first + i * QUARTER, 0.10, 0.30, 0.13, 0.0, 60.0, False) for i in range(3)]
    capped = entry.runtime_data.planner._with_bonus_cap(slots)
    assert [round(s.sell, 3) for s in capped] == [0.13, 0.13, 0.10]  # 4,900 + 60 + 60 ≥ 5,000 from the third
    assert capped[2].sell_battery == pytest.approx(0.10)
    costs.days["2027-01-04"]["export_kwh"] = 3800.0
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02, "tariff_contract_start": "2026-03-15"})
    # A new delivery year starts tomorrow (the day-ahead prices): counted from that day, so 0 used.
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02, "tariff_contract_start": "2026-01-06"})
    tomorrow = today + timedelta(days=1)
    assert provider.tariffs_for(today).bonus_used_kwh == pytest.approx(5000.0)  # since 1-1-2027: the cap reached today
    assert provider.tariffs_for(tomorrow).bonus_used_kwh == 0.0
    assert provider.tariffs_for(tomorrow).sell(0.10, noon + timedelta(days=1))[0] == pytest.approx(0.13)
    diag = provider.diagnostics()
    assert diag["bonus"]["contract_start_set"] is True and "2026-03-15" not in json.dumps(diag["bonus"])


def test_the_contract_start_is_a_date() -> None:
    from custom_components.zephyr.settings_schema import BY_KEY, apply_changes

    assert BY_KEY["tariff_contract_start"].kind == "date"
    base = {"p1_entity": "sensor.p1"}
    good = apply_changes(base, {"tariff_contract_start": "2026-03-15"})
    assert not good.errors and good.options["tariff_contract_start"] == "2026-03-15"
    bad = apply_changes(base, {"tariff_contract_start": "15-03-2026"})
    assert bad.errors == {"tariff_contract_start": "not_a_date"}
    assert (
        "tariff_contract_start"
        not in apply_changes(base | {"tariff_contract_start": "2026-03-15"}, {"tariff_contract_start": None}).options
    )


async def test_core_015_no_bonus_with_a_home_battery(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """VERZOEK-zephyr-kern-0.15-bonusregels: NextEnergy gives no bonus to a household with a home
    battery (ZEPHYR's always has one): a repair says so, the bonus is 0, no contract start asked."""
    from custom_components.zephyr.tariff_provider import ISSUE_BONUS_HOUSEHOLD, ISSUE_CONTRACT_START

    entry = await _setup(hass, fake_sets, freezer)
    freezer.move_to("2027-01-05T11:00:00+00:00")
    provider = entry.runtime_data.tariffs
    assert provider is not None
    provider.apply_options({"tariff_supplier": "nextenergy", "tariff_markup_import": 0.02, "tariff_markup_export": 0.0})
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, ISSUE_BONUS_HOUSEHOLD) is not None
    assert issues.async_get_issue(DOMAIN, ISSUE_CONTRACT_START) is None
    today = dt_util.now().date()
    noon = dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0)
    tariffs = provider.tariffs_for(today)
    assert tariffs.bonus_eur_year == 75 and not tariffs.bonus_battery_household
    assert tariffs.bonus(0.06, True, noon) == 0.0
    import dataclasses

    assert dataclasses.replace(tariffs, has_battery=False).bonus(0.06, True, noon) == pytest.approx(0.03)
    status = provider.bonus_status()
    assert status is not None and status["household_battery_excluded"] and not status["contract_start_needed"]
    # Zonneplan: a bonus for this household, no repair.
    provider.apply_options({"tariff_supplier": "zonneplan", "tariff_markup_import": 0.02})
    assert issues.async_get_issue(DOMAIN, ISSUE_BONUS_HOUSEHOLD) is None


async def test_no_battery_export_while_the_solar_bonus_runs(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """OPDRACHT-zonnebonus-geen-accu-export-in-tijdvak: Budget Thuis (bonus not for the battery):
    within the window no X; after it, past the yearly cap, or with a bonus for the battery: as before."""
    from custom_components.zephyr.core.forecast_plan import HorizonSlot

    entry = await _setup(hass, fake_sets, freezer)
    freezer.move_to("2027-06-15T10:00:00+00:00")
    provider = entry.runtime_data.tariffs
    assert provider is not None
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02})
    planner = entry.runtime_data.planner
    local = dt_util.get_default_time_zone()
    at_21 = datetime(2027, 6, 15, 21, 0, tzinfo=local)
    at_2230 = datetime(2027, 6, 15, 22, 30, tzinfo=local)
    slots = [HorizonSlot(dt_util.as_utc(t), 0.10, 0.30, 0.13, 0.0, 0.0, False) for t in (at_21, at_2230)]
    out = planner._with_battery_sell(slots)
    assert out[0].no_battery_export and out[0].planner_slot().no_battery_export
    assert not out[1].no_battery_export  # after 22:00: outside the window
    # Past the yearly cap the bonus is gone, and so is the restriction.
    costs = entry.runtime_data.costs
    costs.days.update({"2027-06-01": {"export_kwh": 5200.0}})
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02, "tariff_contract_start": "2027-01-01"})
    assert not planner._with_battery_sell(slots)[0].no_battery_export
    # A bonus that counts for the battery too (Zonneplan): no restriction.
    provider.apply_options({"tariff_supplier": "zonneplan", "tariff_markup_import": 0.02})
    assert not any(s.no_battery_export for s in planner._with_battery_sell(slots))


async def test_an_unpublished_import_margin_keeps_the_supplier_rules(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """OPDRACHT-ui-opslag-niet-gepubliceerd §4: Budget Thuis publishes no import margin. Without one
    ZEPHYR keeps Budget Thuis (its bonus, its rules) with the margin at 0 and asks for it."""
    from custom_components.zephyr.tariff_provider import ISSUE_MISSING

    entry = await _setup(hass, fake_sets, freezer)
    freezer.move_to("2027-01-05T11:00:00+00:00")
    provider = entry.runtime_data.tariffs
    assert provider is not None
    _drop(provider, "budget_thuis", "markup_import")
    provider.apply_options({"tariff_supplier": "budget_thuis"})
    tariffs = provider.tariffs_for(dt_util.now().date())
    assert tariffs.source != "fallback" and "markup_import" in tariffs.missing
    assert tariffs.solar_bonus > 0  # the supplier's bonus stays
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MISSING)
    assert issue is not None and issue.translation_placeholders is not None
    assert "import margin" in issue.translation_placeholders["fields"]  # words, not the field name
    assert "markup_import" not in issue.translation_placeholders["fields"]
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02})
    assert "markup_import" not in provider.tariffs_for(dt_util.now().date()).missing


async def test_bonus_pct_per_quarter_and_export_best(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """OPDRACHT-horizon-overmorgen-en-bonus-kleur: the bonus % on the quarters in the window, and an
    ``export_best`` note at an export block in it, against the best later export price without it."""
    from types import SimpleNamespace

    from custom_components.zephyr.core.forecast_plan import QUARTER, HorizonSlot
    from custom_components.zephyr.core.planner import Action

    entry = await _setup(hass, fake_sets, freezer)
    freezer.move_to("2027-01-05T08:00:00+00:00")
    provider = entry.runtime_data.tariffs
    assert provider is not None
    provider.apply_options({"tariff_supplier": "budget_thuis", "tariff_markup_import": 0.02})
    planner = entry.runtime_data.planner
    local = dt_util.get_default_time_zone()
    starts = [datetime(2027, 1, 5, 12, 0, tzinfo=local), datetime(2027, 1, 5, 19, 0, tzinfo=local)]
    slots = [HorizonSlot(dt_util.as_utc(t) + i * QUARTER, 0.10, 0.30, 0.13, 0.0, 0.0, False) for t in starts for i in range(2)]
    out = planner._with_battery_sell(slots)
    assert out[0].bonus_pct == pytest.approx(30.0) and out[2].bonus_pct is None  # Budget Thuis 2027: 30 %, not at 19:00
    out = [s if s.bonus_pct is None else dataclasses.replace(s, sell=0.13) for s in out]
    out[2:] = [dataclasses.replace(s, sell=0.11) for s in out[2:]]
    outcome = SimpleNamespace(
        slots=out, plan=SimpleNamespace(actions=[Action.HOLD_EXPORT, Action.HOLD_EXPORT, Action.HOLD, Action.HOLD]), why_notes=[]
    )
    planner._note_export_best(outcome)
    note = outcome.why_notes[0]
    assert note["code"] == "export_best" and note["at"] == "12:00" and note["bonus_pct"] == pytest.approx(30.0)
    assert note["sell"] == pytest.approx(0.13) and note["compare_sell"] == pytest.approx(0.11) and note["compare_at"] == "19:00"

    # a later quarter pays more than the bonus quarter: no "pays most, more than" comparison
    out[2:] = [dataclasses.replace(s, sell=0.15) for s in out[2:]]
    outcome.slots, outcome.why_notes = out, []
    planner._note_export_best(outcome)
    note = outcome.why_notes[0]
    assert note["sell"] == pytest.approx(0.13) and note["compare_sell"] is None and note["compare_at"] is None


async def test_a_supplier_option_is_turned_on_live(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """Core 0.16: Frank Energie offers *Slim Terugleveren*; turned on, the export price gets the
    bonus (15 % of the market price by day, with VAT on top), without a reload."""
    from custom_components.zephyr.ws_settings import ws_tariff_options

    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="frank_energie", tariff_markup_export=-0.02)
    provider = entry.runtime_data.tariffs
    assert provider is not None
    view = provider.options_view()
    assert [o["id"] for o in view["available"]] == ["slim_terugleveren"] and view["on"] == []
    day = date(2026, 12, 2)
    start = datetime(2026, 12, 2, 12, 0, tzinfo=dt_util.get_default_time_zone())
    without = provider.tariffs_for(day)
    assert without.options == () and without.solar_bonus == 0.0

    class Conn:
        def __init__(self) -> None:
            self.results: list[Any] = []

        def send_result(self, _id: int, result: Any) -> None:
            self.results.append(result)

        def send_error(self, _id: int, code: str, message: str) -> None:
            self.results.append({"error": code})

    conn = Conn()
    ws_tariff_options.__wrapped__(hass, conn, {"id": 1, "type": "zephyr/tariffs/options", "options": ["nonsense"]})  # type: ignore[attr-defined]
    assert conn.results[-1]["errors"] == {"options": "unknown_option"}
    ws_tariff_options.__wrapped__(hass, conn, {"id": 2, "type": "zephyr/tariffs/options", "options": ["slim_terugleveren"]})  # type: ignore[attr-defined]
    await hass.async_block_till_done()
    assert conn.results[-1]["ok"] and conn.results[-1]["tariff_options"]["on"] == ["slim_terugleveren"]
    assert entry.state.value == "loaded" and entry.runtime_data.tariffs is provider  # no reload
    with_option = provider.tariffs_for(day)
    assert with_option.options == ("slim_terugleveren",) and with_option.solar_bonus == 15.0 and with_option.bonus_vat
    sell_without, _ = without.sell(0.10, start, True)
    sell_with, _ = with_option.sell(0.10, start, True)
    assert sell_with == pytest.approx(sell_without + 0.10 * 0.15 * 1.21, abs=1e-6)

    # §3: the supplier no longer offers it (another supplier chosen with the option still on): a notice.
    from custom_components.zephyr.tariff_provider import ISSUE_OPTION_GONE

    provider.apply_options({**entry.options, "tariff_supplier": "tibber"})
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_OPTION_GONE)
    assert issue is not None and issue.translation_placeholders["options"] == "slim_terugleveren"
    assert provider.tariffs_for(day).options == ()
    provider.apply_options({**entry.options, "tariff_supplier": "frank_energie"})
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_OPTION_GONE) is None


async def test_no_feed_in_option_turns_on_by_itself(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    """VERZOEK-zephyr-optie-zonder-teruglevering: ANWB's option ``zonder_teruglevering`` (table of
    2027) is on by itself while the user never chose and nothing was exported over 30 days; the
    user's own choice wins, and with export it stays off."""
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="anwb_energie")
    freezer.move_to("2027-01-05T11:00:00+00:00")
    provider = entry.runtime_data.tariffs
    assert provider is not None and provider.table is not None
    own = {k: v for k, v in entry.options.items() if k != "tariff_markup_import"}  # the table's margin, not an own one
    provider.apply_options({**own, "tariff_supplier": "anwb_energie"})
    day = dt_util.now().date()
    # Not enough days measured yet: unknown, the option stays off.
    assert provider.feeds_in() is None and provider.supplier_options() == ()
    with_export = provider.tariffs_for(day).markup_import
    # Twenty days without export: on by itself, the lower margin.
    provider.export_days = lambda _days: (20, 0.0)
    assert provider.supplier_options() == ("zonder_teruglevering",)
    view = provider.options_view()
    assert view["on"] == ["zonder_teruglevering"] and view["auto"] == ["zonder_teruglevering"]
    assert view["markup_import"] < with_export
    assert ir.async_get(hass).async_get_issue(DOMAIN, "tariff_option_unavailable") is None
    # Export measured: off again.
    provider.export_days = lambda _days: (20, 12.5)
    assert provider.supplier_options() == () and provider.tariffs_for(day).markup_import == pytest.approx(with_export)
    # The user's own choice (none) wins over the automatic one.
    provider.export_days = lambda _days: (20, 0.0)
    provider.apply_options({**own, "tariff_supplier": "anwb_energie", "tariff_options": []})
    assert provider.supplier_options() == () and provider.options_view()["auto"] == []


async def test_an_own_bonus_percentage_replaces_the_tables(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """The bill's percentage instead of Frank's "about 15 %"; never a bonus where the supplier has none."""
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="frank_energie", tariff_markup_export=-0.02)
    provider = entry.runtime_data.tariffs
    assert provider is not None
    day = date(2026, 12, 2)
    frank = {**entry.options, "tariff_options": ["slim_terugleveren"]}
    provider.apply_options(frank)
    assert provider.tariffs_for(day).solar_bonus == 15.0
    provider.apply_options({**frank, "tariff_solar_bonus": 12.0})
    assert provider.tariffs_for(day).solar_bonus == 12.0
    provider.apply_options({**entry.options, "tariff_solar_bonus": 12.0})  # Frank without the option: no bonus
    assert provider.tariffs_for(day).solar_bonus == 0.0


async def test_a_beta_reads_the_next_channel_and_falls_back_on_stable(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, hass_storage: dict[str, Any]
) -> None:
    """VERZOEK-zephyr-twee-kanalen 1: a beta reads ``/v2/next/``, the stable one when next is not
    reachable; back on a stable release a stored next table is not used."""
    from custom_components.zephyr.tariff_provider import NEXT_URL, is_prerelease

    assert is_prerelease("2026.12.3b1") and is_prerelease("2027.1.0rc2") and not is_prerelease("2026.12.2")
    provider = TariffProvider(hass, "test", {"tariff_supplier": "tibber"})
    await provider.async_start()
    assert provider.channel == "stable"  # the manifest of a release
    provider.channel = "next"
    nxt = _shipped()
    nxt["updated"] = "2099-02-01"
    body = json.dumps(nxt, separators=(",", ":")).encode()
    aioclient_mock.get(NEXT_URL + "meta.json", text=json.dumps({"format": 2, "sha256": hashlib.sha256(body).hexdigest()}))
    aioclient_mock.get(NEXT_URL + "tariffs.json", content=body)
    assert await REAL_FETCH(provider)
    assert provider.fetched_channel == "next" and provider.table.updated.isoformat() == "2099-02-01"
    assert provider.diagnostics()["channel"] == "next"
    await hass.async_block_till_done()
    # A stable release after the beta: the stored next table is dropped.
    again = TariffProvider(hass, "test", {"tariff_supplier": "tibber"})
    await again.async_start()
    assert again.origin == "bundled" and again.fetched_channel is None
    # Next not reachable: the beta takes the stable channel.
    aioclient_mock.clear_requests()
    aioclient_mock.get(NEXT_URL + "meta.json", status=404)
    stable = _shipped()
    stable["updated"] = "2099-03-01"
    _publish(aioclient_mock, stable)
    again.channel = "next"
    assert await REAL_FETCH(again)
    assert again.fetched_channel == "stable" and again.table.updated.isoformat() == "2099-03-01"


async def test_the_double_energy_tax_choice_and_the_table(hass: HomeAssistant) -> None:
    """Core 0.22: automatic follows the table (a correction that needs the supplier's steering is
    unknown, so not counted); yes and no win."""
    from datetime import date

    day = date(2027, 2, 1)
    provider = TariffProvider(hass, "test", {"tariff_supplier": "nextenergy"})
    await provider.async_start()
    view = provider.tax_relief_view(day)
    assert view is not None and view["auto"] is None and view["status"] == "pending" and "supplier_steering" in view["requires"]
    assert provider.tariffs_for(day).battery_tax_relief is None
    provider.apply_options({"tariff_supplier": "nextenergy", "tariff_battery_tax_relief": "yes"})
    rates = provider.tariffs_for(day)
    assert rates.battery_tax_relief is True and rates.tax_relief_per_kwh() == pytest.approx(rates.energy_tax * rates.vat_factor)
    assert provider.tax_relief_view(day)["auto"] is None  # the table's own answer stays visible
    provider.apply_options({"tariff_supplier": "energyzero"})
    assert provider.tariffs_for(day).battery_tax_relief is True  # linked battery: the table says yes
    provider.apply_options({"tariff_supplier": "energyzero", "tariff_battery_tax_relief": "no"})
    assert provider.tariffs_for(day).battery_tax_relief is False
