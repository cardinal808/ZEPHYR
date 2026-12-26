"""Price sources in Home Assistant: find them, check them, recommend one (IDEE-prijsbron-automatisch).

ZEPHYR needs the bare day-ahead price per kWh. This module looks in the entity registry for
sensors of known price integrations (by platform, not by name), reads a day of prices from the
ones ZEPHYR can read, and checks them against EnergyZero's bare prices (``core/price_source``).
Integrations of suppliers (all-in prices) are listed but not offered as a source: later they can
check ZEPHYR's own all-in price.

Readable now: Nord Pool from HACS (``raw_today``), Nord Pool of HA itself (its action), ENTSO-E
from HACS (its sensor with ``prices``) and EnergyZero. Listed but not readable yet: easyEnergy.

Only what the integrations show in a running HA is used (their sensors and actions), never
their code (clean room). A repair issue says when the chosen sensor is not the bare price.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CONF_PRICE_ALL_IN, CONF_PRICE_ENTITY, DOMAIN, LOGGER
from .core.forecast_plan import market_slots
from .core.price_source import BARE, CENTS, DIFFERENT, MARKUP, UNKNOWN, VAT, Verdict, classify, hourly, resolution_minutes
from .prices import ENERGYZERO, NORDPOOL, _price_state, async_fetch_day, converts, entsoe_raw, raw_from_response, set_convert

if TYPE_CHECKING:
    from . import ZephyrConfigEntry

ISSUE_NOT_BARE: Final = "price_source_not_bare"
ISSUE_ALL_IN_BARE: Final = "price_source_all_in_bare"
CONVERTIBLE: Final = (VAT, CENTS)
"""Not bare, but ZEPHYR turns it bare itself (OPDRACHT-ui-prijsbron-met-btw-doodlopend): VAT off, or
cents to euros. A markup is not: its amount is not known reliably."""
DEFAULT_VAT: Final = 21.0
"""*This source is already all-in* is on, but the sensor gives the bare price: ZEPHYR would take
margin, energy tax and VAT off a second time."""
MARKET: Final = {NORDPOOL: "Nord Pool", "entsoe": "ENTSO-E", "energyzero": "EnergyZero", "easyenergy": "easyEnergy"}
"""Integrations with the bare market price."""
SUPPLIERS: Final = {
    "tibber": "Tibber",
    "zonneplan_one": "Zonneplan",
    "zonneplan": "Zonneplan",
    "frank_energie": "Frank Energie",
    "energievanons": "Energie VanOns",
    "essent": "Essent",
    "mijndomein_energie": "Mijndomein Energie",
    "zondergas": "ZonderGas",
}
"""Integrations of suppliers (all-in prices). A valid source: the price of now comes from the sensor,
the prices ahead from EnergyZero with the supplier's tariffs (OPDRACHT-prijsbron-all-in-dubbel, new decision)."""
TABLE_SUPPLIER: Final = {
    "tibber": "tibber",
    "zonneplan_one": "zonneplan",
    "zonneplan": "zonneplan",
    "frank_energie": "frank_energie",
    "energievanons": "energie_vanons",
    "essent": "essent",
}
"""Supplier integration → the supplier in the tariff table (the others are not in it)."""
ENTSOE: Final = "entsoe"
ISSUE_SUPPLIER: Final = "price_source_supplier"
"""Issue of 0.8.x (#422) that replaced a supplier's sensor; removed at the start."""
ORDER: Final = ("nordpool_hacs", "nordpool_core", "entsoe", "energyzero")
_REFERENCE: Final = "price_reference"


def is_supplier(hass: HomeAssistant, entity: Any) -> bool:
    """Is ``entity`` a sensor of a supplier's integration (an all-in price, not the market)?"""
    if not isinstance(entity, str) or not entity:
        return False
    reg = er.async_get(hass).async_get(entity)
    return reg is not None and reg.platform in SUPPLIERS


def supplier_platform(hass: HomeAssistant, entity: Any) -> str | None:
    """The supplier integration of ``entity`` (``tibber`` …), or None."""
    if not isinstance(entity, str) or not entity:
        return None
    reg = er.async_get(hass).async_get(entity)
    return reg.platform if reg is not None and reg.platform in SUPPLIERS else None


def table_supplier(hass: HomeAssistant, entity: Any) -> str | None:
    """The tariff-table supplier of a supplier's sensor (Tibber → ``tibber``), or None."""
    platform = supplier_platform(hass, entity)
    return TABLE_SUPPLIER.get(platform) if platform else None


async def _reference(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[datetime, float]:
    """EnergyZero's bare prices per hour of today, once per day."""
    today = dt_util.now().date()
    cache: dict[str, Any] = hass.data.setdefault(DOMAIN, {}).setdefault(_REFERENCE, {})
    if cache.get("day") == today.isoformat() and cache.get("prices"):
        return dict(cache["prices"])
    costs = entry.runtime_data.costs
    if costs is None:
        return {}
    prices, _failed = await costs._energyzero(today, today + timedelta(days=1), dt_util.get_default_time_zone())
    if prices:
        cache.update({"day": today.isoformat(), "prices": prices})
    return prices


async def _core_today(hass: HomeAssistant, config_entry: str, area: str) -> list[tuple[datetime, float]]:
    """Today's prices from HA's own Nord Pool (its action), €/kWh."""
    try:
        response = await hass.services.async_call(
            NORDPOOL,
            "get_prices_for_date",
            {"config_entry": config_entry, "date": dt_util.now().date().isoformat(), "areas": area},
            blocking=True,
            return_response=True,
        )
    except Exception as err:  # an integration that does not answer: not a usable source now
        LOGGER.debug("Nord Pool prices for the source check not available: %s", err)
        return []
    return [(s.start, s.price) for s in market_slots({"raw_today": raw_from_response(response, area), "unit": "EUR/kWh"})]


def _energyzero_sensor(registry: er.EntityRegistry, config_entry: str) -> str | None:
    """The sensor that stands for EnergyZero in the list: its electricity price of the current hour
    (``…_today_energy_current_hour_price``), else a current market price, else the first. Never a gas
    sensor: with a translated entity name ``…_gas_market_price_…`` could come first (25-12). None
    when the integration has only gas sensors."""
    entries = sorted(
        (e for e in registry.entities.values() if e.config_entry_id == config_entry and e.domain == "sensor"),
        key=lambda e: e.entity_id,
    )
    sensors = [e for e in entries if "gas" not in (e.unique_id or "").lower() and "gas" not in e.entity_id.lower()]
    energy = [e for e in sensors if (e.unique_id or "").endswith("today_energy_current_hour_price")]
    market = [e for e in sensors if "market" in e.entity_id and "current" in e.entity_id] or [e for e in sensors if "market" in e.entity_id]
    chosen = energy or market or sensors
    return chosen[0].entity_id if chosen else None


_PRICE_WORDS: Final = ("elec", "stroom", "elektriciteit", "power")
_NOW_WORDS: Final = ("current", "huidig", "all_in", "allin", "now", "nu")
_NOT_NOW_WORDS: Final = ("min", "max", "lowest", "highest", "average", "avg", "gemiddeld", "tomorrow", "morgen", "next", "volgend")


def _supplier_sensor(hass: HomeAssistant, registry: er.EntityRegistry, platform: str, config_entry: str | None) -> str | None:
    """The sensor that stands for a supplier's integration in the list: its electricity price of now
    (a number per kWh, not gas, not a lowest/highest/average). None when it has no such sensor (#807:
    Frank Energie's first sensor was its price resolution, a setting, not a price)."""
    found: list[tuple[int, str]] = []
    for reg in registry.entities.values():
        if reg.platform != platform or reg.config_entry_id != config_entry or reg.domain != "sensor" or reg.disabled_by is not None:
            continue
        state = hass.states.get(reg.entity_id)
        if state is None or "/kwh" not in str(state.attributes.get("unit_of_measurement") or "").lower():
            continue
        try:
            float(state.state)
        except (TypeError, ValueError):
            continue
        name = reg.entity_id.lower()
        if "gas" in name:
            continue
        score = 2 * any(w in name for w in _PRICE_WORDS) + any(w in name for w in _NOW_WORDS) - 3 * any(w in name for w in _NOT_NOW_WORDS)
        found.append((-score, reg.entity_id))
    return min(found)[1] if found else None


def _today(slots: list[tuple[datetime, float]]) -> list[tuple[datetime, float]]:
    today = dt_util.now().date()
    return [(start, price) for start, price in slots if dt_util.as_local(start).date() == today]


async def async_sources(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any]:
    """All price sources found, checked, with the one ZEPHYR recommends."""
    registry = er.async_get(hass)
    current = entry.options.get(CONF_PRICE_ENTITY)
    # Core 0.12 (P5b): Belgium needs the Belgian day-ahead price (Nord Pool area BE, ENTSO-E
    # zone BE); EnergyZero and the check against it are Dutch only.
    from .websocket_api import tariff_country

    runtime = getattr(entry, "runtime_data", None)
    tariffs = runtime.tariffs if runtime is not None else None
    country = tariff_country(hass, entry.options, tariffs.table if tariffs is not None else None)
    reference: dict[datetime, float] | None = None
    candidates: list[dict[str, Any]] = []
    listed: set[tuple[str, str | None]] = set()
    for reg in list(registry.entities.values()):
        if reg.domain != "sensor" or reg.disabled_by is not None:
            continue
        platform = reg.platform
        state = hass.states.get(reg.entity_id)
        item: dict[str, Any] = {"entity": reg.entity_id, "name": state.name if state is not None else reg.entity_id}
        slots: list[tuple[datetime, float]] | None = None
        if platform == NORDPOOL and state is not None and "raw_today" in state.attributes:
            item.update({"integration": "Nord Pool (Marketplace)", "kind": "nordpool_hacs", "readable": True})
            currency = state.attributes.get("currency")
            if currency is not None and str(currency).upper() != "EUR":
                item.update({"readable": False, "reason": "currency"})
            else:
                slots = [(s.start, s.price) for s in market_slots(state.attributes)]
        elif platform == NORDPOOL and (reg.unique_id or "").endswith("-current_price") and reg.config_entry_id:
            item.update({"integration": "Nord Pool", "kind": "nordpool_core", "readable": True})
            area = reg.unique_id.split("-", 1)[0]
            item["area"] = area
            if not hass.services.has_service(NORDPOOL, "get_prices_for_date"):
                # 25-12: its sensor is in the registry, but HA's own Nord Pool is not loaded (most
                # often because the HACS integration of the same name replaces it): no prices.
                item.update({"readable": False, "reason": "nordpool_not_loaded"})
            # The sensor as it is (not turned back from all-in): the check judges the sensor itself.
            elif reg.entity_id == current and (shown := _price_state(hass, current)) is not None and "raw_today" in shown.attributes:
                slots = [(s.start, s.price) for s in market_slots(shown.attributes)]
            else:
                slots = await _core_today(hass, reg.config_entry_id, area)
        elif platform == ENERGYZERO and country != "NL":
            item.update({"integration": "EnergyZero", "kind": "energyzero", "readable": False, "reason": "country"})
            slots = None
        elif platform == ENERGYZERO and reg.config_entry_id:
            key: tuple[str, str | None] = (platform, reg.config_entry_id)
            ours = _energyzero_sensor(registry, reg.config_entry_id)
            if key in listed or reg.entity_id != ours:
                continue  # one line per integration: its market price sensor
            listed.add(key)
            item.update({"integration": "EnergyZero", "kind": "energyzero", "readable": True})
            try:
                raw = await async_fetch_day(hass, (ENERGYZERO, reg.config_entry_id, None), dt_util.now().date())
            except Exception as err:  # an older EnergyZero without quarters, or away
                LOGGER.debug("EnergyZero prices for the source check not available: %s", err)
                raw = []
            slots = [(s.start, s.price) for s in market_slots({"raw_today": raw, "unit": "EUR/kWh"})]
        elif platform == ENTSOE and state is not None and (entsoe := entsoe_raw(state.attributes, dt_util.now().date())) is not None:
            # 4-12: the ENTSO-e integration's sensor with all prices (``prices``, {time, price}, €/kWh).
            item.update({"integration": "ENTSO-E", "kind": "entsoe", "readable": True})
            slots = [(s.start, s.price) for s in market_slots({**state.attributes, **entsoe})]
        elif platform == ENTSOE:
            continue  # its other sensors (lowest, highest, now): one line for the integration
        elif platform == NORDPOOL:
            continue  # HA's Nord Pool: its price of now stands for the area; not *last updated* and the like
        elif platform in MARKET or platform in SUPPLIERS:
            key = (platform, reg.config_entry_id)
            if key in listed:
                continue  # one line per integration
            supplier = platform in SUPPLIERS
            if supplier:
                ours = _supplier_sensor(hass, registry, platform, reg.config_entry_id)
                if ours is not None and reg.entity_id != ours:
                    continue  # its electricity price of now stands for it
                if ours is None:
                    listed.add(key)
                    item.update({"integration": SUPPLIERS[platform], "kind": "supplier", "readable": False, "reason": "supplier_no_price"})
                    candidates.append(item)
                    continue  # listed, so the user sees why, but not selectable
            listed.add(key)
            item.update(
                {
                    "integration": SUPPLIERS.get(platform) or MARKET.get(platform),
                    "kind": "supplier" if supplier else platform,
                    "readable": False,  # never recommended: the market sources come first
                    "reason": "supplier_all_in" if supplier else "not_supported_yet",
                }
            )
            if supplier:
                # A valid source all the same: now from the sensor, ahead from EnergyZero.
                item.update({"selectable": True, "supplier": TABLE_SUPPLIER.get(platform), "ahead": "energyzero"})
        else:
            continue
        if item.get("area") is not None and str(item["area"]).upper() != country:
            item["wrong_area"] = True  # e.g. Nord Pool NL with Belgian tariffs
        if slots is not None:
            today = _today(slots)
            item["resolution_minutes"] = resolution_minutes(start for start, _ in today)
            if country == "NL" and reference is None:
                reference = await _reference(hass, entry)
            verdict = classify(hourly(today), reference) if today and reference is not None else Verdict(UNKNOWN, 0)
            item["check"] = verdict.as_dict()
            item["status"] = verdict.status
            if verdict.status in CONVERTIBLE:
                item["converts"] = verdict.status  # selectable: ZEPHYR takes the VAT off or the cents to euros
        candidates.append(item)

    def rank(item: dict[str, Any]) -> tuple[int, int, int, str]:
        kind = item.get("kind")
        order = ORDER.index(kind) if kind in ORDER else len(ORDER)
        return (1 if item.get("wrong_area") else 0, 0 if item.get("status") == BARE else 1, order, item["entity"])

    readable = sorted((c for c in candidates if c.get("readable")), key=rank)
    recommended = next((c["entity"] for c in readable if c.get("status") == BARE and not c.get("wrong_area")), None)
    if recommended is None:
        recommended = next((c["entity"] for c in readable if c.get("status") == UNKNOWN and not c.get("wrong_area")), None)
    if recommended is None:
        recommended = next((c["entity"] for c in readable if c.get("converts") and not c.get("wrong_area")), None)
    others = [c for c in candidates if not c.get("readable")]
    return {"current": current, "recommended": recommended, "candidates": [*readable, *others], "country": country}


async def async_check(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any] | None:
    """Repair issue when the chosen price sensor is not the bare price (VAT, markup, cents)."""
    current = entry.options.get(CONF_PRICE_ENTITY)
    all_in = bool(entry.options.get(CONF_PRICE_ALL_IN))
    if not current or is_supplier(hass, current):
        # None chosen, or a supplier's sensor: all-in by design, ZEPHYR takes it as such.
        ir.async_delete_issue(hass, DOMAIN, ISSUE_NOT_BARE)
        ir.async_delete_issue(hass, DOMAIN, ISSUE_ALL_IN_BARE)
        await _async_set_convert(hass, entry, current, None)
        return None
    found = await async_sources(hass, entry)
    item = next((c for c in found["candidates"] if c["entity"] == current), None)
    status = item.get("status") if item is not None else None
    if all_in or status in (BARE, MARKUP, DIFFERENT):
        await _async_set_convert(hass, entry, current, None)  # all-in turns VAT back itself
    elif status in CONVERTIBLE:
        await _async_set_convert(hass, entry, current, status)
    # UNKNOWN (no reference today): the last known conversion stays.
    if all_in:
        # Marked all-in: ZEPHYR turns it back into the market price, so "not bare" is right. A sensor
        # that is bare all the same would lose margin, energy tax and VAT a second time: then it is
        # taken as it is until the setting is off (the repair asks for that).
        from .prices import set_checked_bare

        if status is not None and status != UNKNOWN:
            set_checked_bare(current, status == BARE)
        ir.async_delete_issue(hass, DOMAIN, ISSUE_NOT_BARE)
        if status == BARE:
            ir.async_create_issue(
                hass,
                DOMAIN,
                ISSUE_ALL_IN_BARE,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_ALL_IN_BARE,
                translation_placeholders={"entity": current},
            )
        else:
            ir.async_delete_issue(hass, DOMAIN, ISSUE_ALL_IN_BARE)
        return found
    ir.async_delete_issue(hass, DOMAIN, ISSUE_ALL_IN_BARE)
    if status in (None, BARE, UNKNOWN, *CONVERTIBLE):
        ir.async_delete_issue(hass, DOMAIN, ISSUE_NOT_BARE)
    else:
        suggestion = found["recommended"] if found["recommended"] != current else None
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_NOT_BARE,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NOT_BARE,
            translation_placeholders={"entity": current, "reason": str(status), "suggestion": suggestion or "-"},
        )
    return found


def _store(hass: HomeAssistant, entry: ZephyrConfigEntry) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.price_convert")


def _divisor(entry: ZephyrConfigEntry, kind: str) -> float:
    if kind == CENTS:
        return 100.0
    runtime = getattr(entry, "runtime_data", None)
    vat = DEFAULT_VAT
    if runtime is not None and runtime.tariffs is not None:
        try:
            vat = float(getattr(runtime.tariffs.tariffs_for(dt_util.now().date()), "vat", DEFAULT_VAT) or DEFAULT_VAT)
        except Exception:  # a tariff table that cannot answer: the Dutch VAT
            vat = DEFAULT_VAT
    return 1 + vat / 100


async def _async_set_convert(hass: HomeAssistant, entry: ZephyrConfigEntry, entity: str | None, kind: str | None) -> None:
    """Turn the price sensor's VAT or cents off from now on (kept over a restart); replan on a change."""
    before = converts(entity)
    divisor = _divisor(entry, kind) if kind else None
    if before == ((kind, divisor) if kind and divisor else None):
        return
    set_convert(entity, kind, divisor)
    LOGGER.info("Price sensor %s: %s", entity, f"{kind} off (÷ {divisor})" if kind else "used as it is")
    await _store(hass, entry).async_save({"entity": entity, "kind": kind, "divisor": divisor} if kind else {})
    runtime = getattr(entry, "runtime_data", None)
    if runtime is not None and runtime.planner is not None:
        runtime.planner.async_request("prices")


async def async_load_convert(hass: HomeAssistant, entry: ZephyrConfigEntry) -> Callable[[], None]:
    """The conversion found before a restart, for the chosen sensor only; returns the undo."""
    data = await _store(hass, entry).async_load() or {}
    current = entry.options.get(CONF_PRICE_ENTITY)
    if not current or data.get("entity") != current or data.get("kind") not in CONVERTIBLE or entry.options.get(CONF_PRICE_ALL_IN):
        return lambda: None
    try:
        divisor = float(data["divisor"])
    except (KeyError, TypeError, ValueError):
        return lambda: None
    return set_convert(current, str(data["kind"]), divisor)


@callback
def async_schedule(hass: HomeAssistant, entry: ZephyrConfigEntry) -> list[Any]:
    """Check two minutes after the start, and daily after the new prices (14:05)."""

    async def run(_now: Any = None) -> None:
        try:
            await async_check(hass, entry)
        except Exception:  # a check must never stop ZEPHYR
            LOGGER.exception("Price source check failed")

    for key in (ISSUE_SUPPLIER, f"{ISSUE_SUPPLIER}_none"):
        ir.async_delete_issue(hass, DOMAIN, key)  # #422 replaced a supplier's sensor; it is a valid source now
    return [
        async_call_later(hass, 120, run),
        async_track_time_change(hass, run, hour=14, minute=5, second=0),
        # The repairs are not removed at an unload (HA would forget an *Ignore*); the check removes
        # them once the cause is gone (OPDRACHT-melding-alleen-lezen-elke-herstart §3).
    ]
