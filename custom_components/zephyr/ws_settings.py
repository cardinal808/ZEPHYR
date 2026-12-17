"""Websocket: the settings, price sources, aircos and curtailing inverters.

Split off from websocket_api.py without a change in behaviour (audit §4).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import async_response, require_admin, websocket_command
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_EXCLUDED_MODES,
    CONF_PREFERRED_SET,
    CONF_SOLAR_ENERGY,
    DEFAULT_EXCLUDED_MODES,
    DOMAIN,
    HVAC_MODE_CHOICES,
)
from .core.aircos import breaker_value, default_not_from_battery
from .core.degree_days import DEFAULT_COOLING_LIMIT_C
from .core.devices import FLOORS as DEVICE_FLOORS
from .language import text_language
from .solar_counters import looks_daily, solar_counter_entities

if TYPE_CHECKING:
    from . import ZephyrConfigEntry
from .ws_common import _can_cool, _entry
from .ws_now import _airco_suggestions
from .ws_sets import _set_numbers
from .ws_tools import KEEP_FIELDS


def _aircos_view(hass: HomeAssistant, entry: ZephyrConfigEntry) -> list[dict[str, Any]]:
    """The list for Instellingen → Correcties (OPDRACHT-meerdere-aircos §5)."""
    from .const import CONF_EXCLUDED_AIRCOS, CONF_EXCLUDED_CLIMATE, CONF_EXCLUDED_ENERGY
    from .consumer_store import effective_options
    from .core.aircos import aircos_from_options, is_irregular, meter_warnings, shared_with

    control = entry.runtime_data.control
    # All large consumers, also those that may run from the battery (OPDRACHT-verbruikers-temperatuur).
    # From the options, not ``control.consumers``: the panel also shows the second one of a pair on
    # one device, which is not counted (OPDRACHT-verbruikers-dubbel-herkennen).
    aircos = aircos_from_options(
        effective_options(entry), energy_key=CONF_EXCLUDED_ENERGY, climate_key=CONF_EXCLUDED_CLIMATE, list_key=CONF_EXCLUDED_AIRCOS
    )
    shared = shared_with(aircos)
    warnings = meter_warnings(aircos)
    kinds = control.airco_meter_kinds() if control is not None else {}
    house = entry.runtime_data.house
    temperature = entry.runtime_data.temperature_use
    now = time.monotonic()
    manager = entry.runtime_data.appliances
    # OPDRACHT-apparaat-en-grote-verbruiker-dubbel: the appliance measuring the same thing.
    also = {consumer.id: manager.appliances[a].name for a, consumer in manager.doubles().items()} if manager is not None else {}
    out = []
    for airco in aircos:
        load = control.excluded.loads.get(airco.id) if control is not None and control.excluded is not None else None
        diag = load.diagnostics(now) if load is not None else {}
        out.append(
            airco.as_dict()
            | {
                "floor": airco.floor or (house.floor_of(airco.id, "airco") if house is not None else None),
                "learned": temperature.learned_view(airco.id) if temperature is not None and airco.temperature else None,
                # OPDRACHT-airco-koelgrens: the climate entity offers cooling (then the panel shows the cooling limit).
                "can_cool": _can_cool(hass, airco.climate_entity),
                "meter_kind": kinds.get(airco.id),
                "power_factor": diag.get("power_factor"),
                "meter_measures_more": bool(diag.get("meter_measures_more")),
                # OPDRACHT-airco-gedeelde-meter §3, §5: the others on the same counter, and a warning
                # when shared meters do not add up (power_differs / power_shared).
                "shared_with": shared.get(airco.id, []),
                # OPDRACHT-airco-buitenunit-stroom: the meter reports the outdoor unit of these too.
                "power_shared_with": (control.power_shared_with() if control is not None else {}).get(airco.id, {}).get("with", []),
                "meter_warning": warnings.get(airco.id),
                "also_appliance": also.get(airco.id),
                # OPDRACHT-ui-reservering: the highest W of the last 30 days, the default of a reservation.
                "max_power_w": control.consumer_max_w.get(airco.id) if control is not None else None,
                # The irregular setting only counts for a consumer kept off the battery: otherwise its
                # use is part of the house and learned with it (show the setting only then).
                "irregular_applies": airco.not_from_battery,
                "irregular_effective": airco.not_from_battery and is_irregular(airco),
                "suggestions": _airco_suggestions(hass, [airco.energy_entity, airco.climate_entity or ""]),
            }
        )
    return out


def _house_temperature_view(entry: ZephyrConfigEntry) -> dict[str, Any] | None:
    use = entry.runtime_data.temperature_use
    return use.house_view() if use is not None and use.house_on else None


def _weather_view(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, str | None]:
    from .const import CONF_WEATHER_ENTITY

    chosen = entry.options.get(CONF_WEATHER_ENTITY) or None
    states = hass.states.async_all("weather")
    return {"chosen": chosen, "used": chosen or (states[0].entity_id if states else None)}


def _source_status(hass: HomeAssistant, entry: ZephyrConfigEntry, key: str, value: Any) -> dict[str, Any] | None:
    """How a source is doing, for the line under it (e.g. "every 1 s", "96 quarter prices")."""
    from .const import CONF_EXCLUDED_CLIMATE, CONF_EXCLUDED_ENERGY, CONF_P1_ENTITY, CONF_P1_EXPORT, CONF_P1_IMPORT, CONF_PRICE_ENTITY

    if not value:
        return {"state": "unset"}
    ids = value if isinstance(value, list) else [value]
    missing = [e for e in ids if hass.states.get(e) is None]
    if missing:
        return {"state": "missing", "entities": missing}
    runtime = entry.runtime_data
    if key == CONF_EXCLUDED_CLIMATE:
        climate = hass.states.get(value)
        assert climate is not None
        if climate.state in ("unavailable", "unknown"):
            return {"state": "unavailable"}
        return {"state": "ok", "mode": climate.state, "action": climate.attributes.get("hvac_action")}
    if key == CONF_EXCLUDED_ENERGY and runtime.control is not None and runtime.control.excluded is not None:
        diag = runtime.control.excluded.first.diagnostics(time.monotonic())
        if not diag["mean_step_interval_s"]:
            return {"state": "ok", "no_step": True}
        return {"state": "ok", "step_kwh": diag["last_step_kwh"], "step_interval_s": diag["mean_step_interval_s"]}
    if key in (CONF_P1_ENTITY, CONF_P1_IMPORT, CONF_P1_EXPORT) and runtime.control is not None:
        result = runtime.control.result
        interval = None if result is None else result.p1_interval
        slow_after = runtime.control.engine.settings.slow_p1_interval
        return {
            "state": "ok",
            "interval_s": None if interval is None else round(interval, 1),
            # OPDRACHT-nul-op-de-meter-eenvoudig §D: the panel shows the grid targets for a slow meter.
            "slow": None if interval is None else interval > slow_after,
            "slow_after_s": slow_after,
        }
    if key == CONF_PRICE_ENTITY:
        # OPDRACHT-prijsbron-all-in-dubbel: no prices is an error (the planner cannot plan); a
        # supplier's sensor is a valid source, prices ahead from Tibber's own or EnergyZero.
        from .price_sources import table_supplier
        from .prices import supplier_ahead

        slots = runtime.planner.inputs.get("price_slots") if runtime.planner is not None else None
        out: dict[str, Any] = {"state": "ok", "price_slots": slots}
        ahead = supplier_ahead(value)
        if ahead is not None:
            now = dt_util.utcnow()
            out.update({"source": "supplier", "ahead": ahead.ahead_source(now) or "energyzero", "price_slots": ahead.ahead(now)})
            own = table_supplier(hass, value)
            chosen = runtime.tariffs.supplier if runtime.tariffs is not None else None
            if own and chosen and chosen != own:
                out["supplier_mismatch"] = {"sensor": own, "tariffs": chosen}  # a line only, no notice
            slots = out["price_slots"]
        if slots == 0:
            out.update({"state": "error", "reason": "no_prices"})
        return out
    return {"state": "ok"}


def settings_view(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any]:
    """Groups, fields, values and source status for the screen Instellingen (SPEC-ui §3.4)."""
    from .const import (
        CONF_PEAK_RESERVE,
        CONF_PEAK_TARGET,
        CONF_TARIFF_CONTRACT_START,
        CONF_TARIFF_COUNTRY,
        CONF_TARIFF_FIXED_MONTH,
        CONF_TARIFF_FIXED_SUPPLY,
        CONF_TARIFF_FIXED_SUPPLY_OFFPEAK,
        CONF_TARIFF_GRID_AREA,
        CONF_TARIFF_REGION,
        CONF_TARIFF_SUPPLIER,
        TARIFF_FIXED,
        TARIFF_OWN,
    )
    from .settings_schema import FIELDS, GROUPS, is_modified

    options = dict(entry.options)
    runtime = entry.runtime_data
    provider = runtime.tariffs
    supplier = options.get(CONF_TARIFF_SUPPLIER, TARIFF_OWN)
    fixed_label = (
        "Vast of variabel contract (eigen bedragen)"
        if text_language(hass, options).startswith("nl")
        else "Fixed or variable contract (own amounts)"
    )
    suppliers: list[dict[str, Any]] = [{"value": TARIFF_OWN, "label": None}, {"value": TARIFF_FIXED, "label": fixed_label}]
    in_use: dict[str, Any] = {}
    table_values: dict[str, Any] = {}
    table = provider.table if provider is not None else None
    if provider is not None:
        if table is not None:
            suppliers += table.supplier_choices()
        in_use = provider.tariffs_for(dt_util.now().date()).as_dict()
        table_values = provider.field_info(dt_util.now().date())
    # OPDRACHT-tarieven-land-netgebied: the country (stored, else of the supplier, else HA's), the
    # Belgian grid areas and the capacity tariff of the chosen one.
    country = tariff_country(hass, options, table)
    grid_areas = table.grid_areas() if table is not None else {}
    area = options.get(CONF_TARIFF_GRID_AREA)
    capacity = table.capacity_tariff(area, dt_util.now().date()) if table is not None and area and country == "BE" else None
    groups: list[dict[str, Any]] = []
    for group in GROUPS:
        fields = []
        for field in (f for f in FIELDS if f.group == group):
            value = options.get(field.key, field.default)
            if field.key == "group_fuse" and value is None and len(runtime.coordinators) < 2:
                continue  # only with more than one set (1-12); shown again once filled in
            item = field.as_dict() | {"value": value, "modified": is_modified(field, options)}
            if field.key == CONF_TARIFF_SUPPLIER:
                item["choices"] = suppliers
            if field.key == CONF_TARIFF_COUNTRY:
                # OPDRACHT-instellingen-eigen-waarde §2: the stored choice, and what ZEPHYR takes without one.
                item["value"] = options.get(CONF_TARIFF_COUNTRY) or None
                item["auto_value"] = tariff_country(hass, {k: v for k, v in options.items() if k != CONF_TARIFF_COUNTRY}, table)
            if field.key == CONF_TARIFF_REGION and table is not None and area:
                # The region of the chosen grid area (what ZEPHYR uses when no region is stored).
                item["auto_value"] = table.grid_area_region(area)
            if field.key == CONF_TARIFF_GRID_AREA:
                item["grid_areas"] = grid_areas
            if field.key == CONF_TARIFF_CONTRACT_START:
                # Core 0.14: only with a supplier whose solar bonus is capped per delivery year.
                item["show_if"] = {"key": CONF_TARIFF_SUPPLIER, "values": table.delivery_year_suppliers() if table is not None else []}
                item["bonus"] = provider.bonus_status() if provider is not None else None
            if field.key == CONF_SOLAR_ENERGY:
                # OPDRACHT-zonteller-dagreset §2: the chosen counters that look like a counter of
                # today (the panel hints that a lifetime counter is more reliable; still allowed).
                item["daily"] = [e for e in solar_counter_entities(options) if looks_daily(hass, e)]
            if field.key == CONF_PREFERRED_SET:
                # The sets by number; the panel writes their names. A stored set that is gone stays choosable.
                item["value"] = options.get(CONF_PREFERRED_SET) or ""
                item["choices"] = [{"value": value, "label": None} for value in ["", *_set_numbers(runtime, options)]]
            if field.tariff:
                # P4 §6: every margin can be set; empty = the table's value (shown with source and date).
                item["active"] = True
                item["in_use"] = in_use.get(field.key.removeprefix("tariff_"))
                item["table"] = table_values.get(field.key.removeprefix("tariff_"))
            if field.key in ("max_charge_power", "max_deliver_power") and runtime.control is not None:
                # OPDRACHT-ui-setgrenzen: the automatic total (sum of what the online sets report).
                parts = runtime.control.auto_power_parts()["charge" if field.key == "max_charge_power" else "deliver"]
                item["auto_value"] = sum(parts)
                item["auto_parts"] = parts
            if field.key in ("min_power_deliver", "min_power_charge") and runtime.control is not None:
                # MEET-W9 §7.1.6: the model's standard (empty) and the floor below which it is refused.
                deliver, charge, source, floor = runtime.control.min_power_model()
                charging = field.key == "min_power_charge"
                item["auto_value"] = charge if charging else deliver
                item["auto_source"] = source
                item["model_floor"] = floor[1] if charging else floor[0]
                item["models"] = sorted({c.model_name for c in runtime.coordinators.values() if c.model_name})
            if field.key == "group_fuse":
                # M7c §6: empty with more than one set = 16 A.
                from .core.engine import DEFAULT_GROUP_FUSE

                item["auto_value"] = DEFAULT_GROUP_FUSE if len(runtime.coordinators) > 1 else None
            if field.key == CONF_PEAK_TARGET and runtime.control is not None:
                # Empty = automatic: the month peak so far, at least 2.5 kW.
                item["auto_value"] = round(runtime.control.engine.peak.auto_target_kw(), 2)
            if field.key == CONF_PEAK_RESERVE and runtime.control is not None:
                # Empty = 2 kWh per set, at most 30 % of the usable charge.
                totals = runtime.totals()
                settings = runtime.control.engine.settings
                usable = (totals.capacity_kwh or 0.0) * max(settings.max_soc - settings.min_soc, 0.0) / 100
                item["auto_value"] = round(runtime.control.peak_reserve_auto(usable, max(totals.sets_online, 1)), 2)
            if field.key == CONF_TARIFF_FIXED_MONTH and provider is not None:
                # Belgium: empty = the supplier's fee + data management incl. VAT; Netherlands: none.
                item["auto_value"] = provider.auto_fixed_month(dt_util.now().date())
            if field.key == CONF_TARIFF_FIXED_SUPPLY_OFFPEAK and options.get(CONF_TARIFF_FIXED_SUPPLY) is not None:
                # Empty = one rate: the supply rate also off-peak.
                item["auto_value"] = options.get(CONF_TARIFF_FIXED_SUPPLY)
            if field.key == "main_fuse":
                # Empty = by the connection (1 × 35 A, 3 × 25 A): the panel shows it as the automatic value.
                from .control import main_fuse

                item["auto_value"] = main_fuse({k: v for k, v in options.items() if k != "main_fuse"})
                # OPDRACHT-ui-hoofdzekering-automatisch: per choice of phases, so the panel shows the
                # automatic value of the phases picked before they are saved.
                rest = {k: v for k, v in options.items() if k not in ("main_fuse", "grid_phases")}
                item["auto_value_by_phases"] = {
                    "1": main_fuse({**rest, "grid_phases": "1"}),
                    "3": main_fuse({**rest, "grid_phases": "3"}),
                }
            if field.group in ("sources", "corrections") and field.kind in ("entity", "entities"):
                item["status"] = _source_status(hass, entry, field.key, value)
            fields.append(item)
        groups.append({"key": group, "fields": fields, "modified": sum(1 for f in fields if f["modified"])})
    return {
        "groups": groups,
        "supplier": supplier,
        # OPDRACHT-prijsbron-all-in-dubbel §4: no supplier (or own tariffs) with a supplier's price
        # sensor: the tariffs of that supplier count (Tibber → ``tibber``).
        "supplier_from_sensor": provider.supplier if provider is not None and getattr(provider, "from_sensor", False) else None,
        # OPDRACHT-eigen-tarieven-apart: with a supplier from the table only the table's margins
        # count; own amounts are kept and count again with own tariffs.
        "tariffs_own_kept": True,
        # OPDRACHT-p1-stil-in-balans §2.3: the P1 sensor reports a change only (notice in Instellingen).
        "p1_reports_on_change_only": bool(
            runtime.control is not None and runtime.control.engine.p1_profile_view(time.monotonic()).get("reports_on_change_only")
        ),
        "own_not_counted": [] if provider is None else list(provider.ignored_own),
        "tariffs_source": in_use.get("source"),
        # Core 0.16: the chosen supplier's options (Frank *Slim Terugleveren*) and which are on.
        "tariff_options": provider.options_view() if provider is not None else {"available": [], "on": []},
        "tariff_country": country,
        "grid_areas": grid_areas,
        "capacity_tariff": capacity,
        # Core 0.11: a supplier of a country without rules yet (Belgium until P5b): no prices, a note.
        "supplier_unsupported": "country" in (in_use.get("missing") or []),
        # Core 0.12: what the tariffs miss now (``grid_area`` for Belgian prices, ``markup_export``, …).
        "tariffs_missing": list(in_use.get("missing") or []),
        "vacation": _vacation(hass, entry),
        "house": runtime.house.view() if runtime.house is not None else [],
        "house_picture": runtime.house.picture_view() if runtime.house is not None else None,
        "aircos": _aircos_view(hass, entry),
        # OPDRACHT-afknijpen-meerdere-omvormers: the inverters ZEPHYR curtails at a negative price.
        "curtail_inverters": _curtail_inverters_view(entry),
        # OPDRACHT-airco-standen: the modes an air conditioner can choose (chips per air conditioner).
        "airco_modes": list(HVAC_MODE_CHOICES),
        # OPDRACHT-verbruikers-temperatuur: the forecast for the outdoor temperature (chosen, or the first weather.*).
        "weather": _weather_view(hass, entry),
        # IDEE-huis-op-buitentemperatuur-zonder-meter: the house's own line (None: off).
        "house_temperature": _house_temperature_view(entry),
        # OPDRACHT-zonneladen-instelbaar: for the hint below the solar thresholds.
        "min_power": runtime.control.engine.settings.min_power if runtime.control is not None else None,
        # The panel hides the markup within saldering once it has ended (as in zephyr/savings).
        "saldering_until": _saldering_until(runtime.costs),
        # OPDRACHT-zon-van-sets-zonder-externe-teller S3: no solar counter chosen and the sets have PV:
        # their solar counts (the line under Sources → Solar).
        "solar_from_sets": runtime.costs.solar_from_sets() if runtime.costs is not None else False,
    }


def _saldering_until(costs: Any) -> str | None:
    """End of saldering while it is still ahead, else None (ended). Without the cost log the default end."""
    from dataclasses import fields

    from .core.costs import Tariffs

    today = dt_util.now().date()
    if costs is not None:
        until = costs.tariffs.tariffs_for(today).saldering_until
    else:
        until = next(f.default for f in fields(Tariffs) if f.name == "saldering_until")
    return until.isoformat() if until > today else None


def _vacation(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any] | None:
    """Vacation now (B42) and the entities the panel switches it with (one path, like automations)."""
    from homeassistant.helpers import entity_registry as er

    vacation = entry.runtime_data.vacation
    if vacation is None:
        return None
    state = vacation.state
    registry = er.async_get(hass)

    def iso(moment: Any) -> str | None:
        return None if moment is None else dt_util.as_local(moment).isoformat()

    return {
        "active": vacation.active(),
        "manual": state.manual,
        "auto": state.auto,
        "until": iso(state.until),
        "started": iso(state.started),
        "entities": {
            "switch": registry.async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_vacation"),
            "until": registry.async_get_entity_id("datetime", DOMAIN, f"{entry.entry_id}_vacation_until"),
        },
    }


@websocket_command({vol.Required("type"): "zephyr/settings/get"})
@callback
def ws_settings_get(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Settings of the installation; everyone may read them, only administrators change them (UI-7)."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    view = settings_view(hass, entry)
    view["can_edit"] = bool(connection.user is not None and connection.user.is_admin)
    connection.send_result(msg["id"], view)


@websocket_command({vol.Required("type"): "zephyr/tariffs/options", vol.Required("options"): vol.All([str], vol.Length(max=20))})
@require_admin
@callback
def ws_tariff_options(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Core 0.16: turn the chosen supplier's options on (the ids in ``options``; the rest off).
    Applied live, no reload. ``{ok, tariff_options}``; an id the supplier does not offer: error
    ``unknown_option``."""
    from .const import CONF_TARIFF_OPTIONS

    entry = _entry(hass)
    provider = entry.runtime_data.tariffs if entry is not None else None
    if entry is None or provider is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    offered = {o["id"] for o in provider.options_view()["available"]}
    unknown = [o for o in msg["options"] if o not in offered]
    if unknown:
        connection.send_result(msg["id"], {"ok": False, "errors": {"options": "unknown_option"}, "unknown": unknown})
        return
    options = {**entry.options, CONF_TARIFF_OPTIONS: list(dict.fromkeys(msg["options"]))}
    if not msg["options"]:
        options.pop(CONF_TARIFF_OPTIONS, None)
    hass.config_entries.async_update_entry(entry, options=options)
    provider.apply_options(options)
    connection.send_result(msg["id"], {"ok": True, "tariff_options": provider.options_view()})


@websocket_command(
    {
        vol.Required("type"): "zephyr/settings/set",
        vol.Optional("changes", default={}): {str: vol.Any(None, bool, int, float, str, [str])},
        vol.Optional("reset", default=[]): [str],
    }
)
@require_admin
@async_response
async def ws_settings_set(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Change settings (UI-7). Sources reload ZEPHYR; the rest goes live without a reload."""
    from .const import TARIFF_FIXED, TARIFF_OWN
    from .settings_schema import apply_changes

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    provider = entry.runtime_data.tariffs
    suppliers = [TARIFF_OWN, TARIFF_FIXED]
    table = provider.table if provider is not None else None
    areas: list[str] = []
    if table is not None:
        suppliers += [c["value"] for c in table.supplier_choices()]
        areas = [a["value"] for region in table.grid_areas().values() for a in region]
    result = apply_changes(
        entry.options,
        msg["changes"],
        msg["reset"],
        suppliers=suppliers,
        entity_ok=lambda entity_id: hass.states.get(entity_id) is not None,
        choices={"tariff_grid_area": areas, CONF_PREFERRED_SET: _set_numbers(entry.runtime_data, entry.options)},
    )
    if table is not None and not result.errors:
        # OPDRACHT-tarieven-land-netgebied: the supplier must be of the country, the grid area of the region.
        new = result.options
        # Without a chosen country: the one shown before this change (not the new supplier's own).
        country = str(new["tariff_country"]) if new.get("tariff_country") else tariff_country(hass, entry.options, table)
        supplier = new.get("tariff_supplier")
        if supplier not in (None, TARIFF_OWN, TARIFF_FIXED) and table.supplier_country(supplier) not in (None, country):
            result.errors["tariff_supplier" if "tariff_supplier" in msg["changes"] else "tariff_country"] = "wrong_country"
        area = new.get("tariff_grid_area")
        if area and country == "BE" and new.get("tariff_region") and table.grid_area_region(area) != new.get("tariff_region"):
            result.errors["tariff_grid_area" if "tariff_grid_area" in msg["changes"] else "tariff_region"] = "wrong_region"
    control = entry.runtime_data.control
    if control is not None:
        # MEET-W9 §7.1.2: not below what the model reaches stably.
        _deliver, _charge, _source, floor = control.min_power_model()
        for key, low in (("min_power_deliver", floor[0]), ("min_power_charge", floor[1])):
            value = result.options.get(key)
            if key in msg["changes"] and value is not None and float(value) < low:
                result.errors[key] = "below_model_floor"
    if result.errors:
        connection.send_result(msg["id"], {"ok": False, "errors": result.errors})
        return
    if result.changed:
        hass.config_entries.async_update_entry(entry, options=result.options)
    connection.send_result(msg["id"], {"ok": True, "changed": list(result.changed), "reload": result.reload})


@websocket_command(
    {
        vol.Required("type"): "zephyr/aircos/update",
        vol.Required("aircos"): [
            {
                vol.Optional("id"): str,
                vol.Optional("name", default=""): str,
                vol.Required("energy_entity"): str,
                vol.Optional("power_entity"): vol.Any(None, str),
                vol.Optional("voltage_entity"): vol.Any(None, str),
                vol.Optional("climate_entity"): vol.Any(None, str),
                vol.Optional("floor"): vol.Any(None, vol.In(DEVICE_FLOORS)),
                vol.Optional("temperature"): bool,
                vol.Optional("heating_limit_c"): vol.All(vol.Coerce(float), vol.Range(min=10, max=22)),
                # OPDRACHT-airco-koelgrens: above this it cools.
                vol.Optional("cooling_limit_c"): vol.All(vol.Coerce(float), vol.Range(min=18, max=28)),
                vol.Optional("outdoor_entity"): vol.Any(None, str),
                vol.Optional("kind"): vol.In(["airco", "heat_pump", "ev", "quooker", "other", "boiler_electric", "boiler_heatpump"]),
                vol.Optional("not_from_battery"): bool,
                # OPDRACHT-airco-standen: the modes of this air conditioner (empty = always from the battery).
                vol.Optional("excluded_modes"): [vol.In(HVAC_MODE_CHOICES)],
                vol.Optional("energy_entities"): [str],
                # Z8d: on the sets' breaker (None, a phase or all three).
                vol.Optional("sets_breaker"): vol.Any(None, vol.In(["L1", "L2", "L3", "all"]), [vol.In(["L1", "L2", "L3", "all"])]),
                # OPDRACHT-onregelmatige-verbruiker-niet-voorspellen: None = the default of the kind.
                vol.Optional("irregular"): vol.Any(None, bool),
                # OPDRACHT-ui-verbruikers-een-lijst §2: a water heater planned as kWh per day.
                vol.Optional("plan_mode"): vol.In(["none", "energy"]),
                vol.Optional("power_w"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=20000))),
                vol.Optional("kwh_per_day"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=200))),
                vol.Optional("ready_at"): vol.All([vol.Match(r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$")], vol.Length(max=2)),
                vol.Optional("interruptible"): bool,
                vol.Optional("switch_entity"): vol.Any(None, str),
                vol.Optional("switch_by_zephyr"): bool,
            }
        ],
        vol.Optional("weather_entity"): vol.Any(None, str),
    }
)
@require_admin
@callback
def ws_aircos_update(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The list of air conditioners from the panel (Instellingen → Correcties); one reload.
    Airco 1 also goes into the two loose options, so the HA options window shows it."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], apply_aircos(hass, entry, msg["aircos"], msg))


def apply_aircos(
    hass: HomeAssistant,
    entry: ZephyrConfigEntry,
    aircos: list[dict[str, Any]],
    msg: Mapping[str, Any],
    check: set[int] | None = None,
) -> dict[str, Any]:
    """Check and store the list of large consumers (also for ``zephyr/consumers/update``). ``check``:
    only these indexes may fail (None: all):
    ``{ok, errors}`` or ``{ok, changed, reload, aircos}``. ``msg`` may carry ``weather_entity``."""
    from .const import CONF_EXCLUDED_AIRCOS, CONF_EXCLUDED_CLIMATE, CONF_EXCLUDED_ENERGY, CONF_WEATHER_ENTITY
    from .core.aircos import FIRST_ID, meter_kind
    from .core.control_loads import BY_CONTROL

    errors: dict[str, str] = {}
    items: list[dict[str, Any]] = []
    used: set[str] = set()
    from .consumer_store import consumer_items, migrated, write_items

    stable = migrated(entry)
    """Since step 3 the ids are subentry ids: never renumbered (airco 1 is not special any more)."""
    previous = {str(i.get("id")): i for i in consumer_items(entry)}
    for index, raw in enumerate(aircos):
        ident = FIRST_ID if index == 0 and not stable else (raw.get("id") or "")
        if stable and index == 0 and not ident:
            # As before: the first one without an id is airco 1 (when no other one in the list has that id).
            ident = FIRST_ID if FIRST_ID not in {str(r.get("id")) for r in aircos} else ""
        if index == 0 and previous.get(str(raw.get("id")), {}).get("by") == BY_CONTROL:
            ident = str(raw.get("id"))  # Z5: a load of ZEPHYR Control keeps its id, also as the first one
        if (index > 0 or stable) and (not ident or ident in used or (ident == FIRST_ID and not stable)):
            ident = next(
                f"airco_{n}"
                for n in range(2, 100)
                if f"airco_{n}" not in used and f"airco_{n}" not in {str(r.get("id")) for r in aircos[index + 1 :]}
            )
        used.add(ident)
        # A field the panel does not send keeps its stored value (a panel of before 0.8.246 sends
        # none of the new fields: saving there must not switch them off).
        before = previous.get(ident, {})
        raw = {**{k: before[k] for k in KEEP_FIELDS if k in before and k not in raw}, **raw}
        entity_keys = ("energy_entity", "power_entity", "voltage_entity", "climate_entity", "floor", "outdoor_entity")
        item = {"id": ident, "name": raw.get("name", "")} | {key: raw.get(key) or None for key in entity_keys}
        item["heating_limit_c"] = float(raw.get("heating_limit_c", 16.0))
        item["cooling_limit_c"] = float(raw.get("cooling_limit_c", DEFAULT_COOLING_LIMIT_C))
        item["kind"] = raw.get("kind", "airco")
        # A charge point is never forecast on the outdoor temperature (OPDRACHT-ui-verbruiker-naam-per-soort).
        item["temperature"] = bool(raw.get("temperature")) and item["kind"] not in ("ev", "quooker")
        # Default: an air conditioner and a charge point are not fed from the battery (as before for
        # the air conditioner); a heat pump or other may be.
        item["not_from_battery"] = (
            bool(raw["not_from_battery"]) if "not_from_battery" in raw else default_not_from_battery(str(item["kind"]))
        )
        if item["kind"] == "airco":
            if "excluded_modes" in raw:
                item["excluded_modes"] = [m for m in HVAC_MODE_CHOICES if m in raw["excluded_modes"]]
            else:
                # Not sent (older panel): as stored, else the shared list when not fed from the battery.
                shared = entry.options.get(CONF_EXCLUDED_MODES, DEFAULT_EXCLUDED_MODES)
                item["excluded_modes"] = list(shared) if item["not_from_battery"] else []
            if item["climate_entity"] and "excluded_modes" in raw:
                item["not_from_battery"] = bool(item["excluded_modes"])  # with a climate the modes are the choice
        extra = [e for e in dict.fromkeys(raw.get("energy_entities") or []) if e and e != item["energy_entity"]]
        item["energy_entities"] = [item["energy_entity"], *extra]
        if item["kind"] != "airco":
            item["climate_entity"] = None  # only an air conditioner has a climate entity and modes
        # OPDRACHT-verbruiker-opslaan-faalt-door-andere-verbruiker §1: a sensor that is gone only
        # blocks when it was just chosen; one stored before is kept as it was.
        kept_extra = set(before.get("energy_entities") or [])
        for n, extra_entity in enumerate(extra):
            if hass.states.get(extra_entity) is None and extra_entity not in kept_extra:
                errors[f"{index}.energy_entities.{n + 1}"] = "not_found"
        for key in ("energy_entity", "power_entity", "voltage_entity", "climate_entity", "outdoor_entity"):
            value = item[key]
            if value and hass.states.get(str(value)) is None and before.get(key) != value:
                errors[f"{index}.{key}"] = "not_found"
        if item["climate_entity"] and not item["climate_entity"].startswith("climate."):
            errors[f"{index}.climate_entity"] = "not_climate"
        meter = hass.states.get(item["power_entity"]) if item["power_entity"] else None
        if meter is not None:
            kind = meter_kind(meter.attributes.get("unit_of_measurement"), meter.attributes.get("device_class"))
            if kind is None:
                errors[f"{index}.power_entity"] = "bad_unit"
            elif kind != "current":
                item["voltage_entity"] = None  # a voltage only goes with a current meter
        item["sets_breaker"] = breaker_value(raw.get("sets_breaker"))
        item["irregular"] = raw.get("irregular") if isinstance(raw.get("irregular"), bool) else None
        if item["sets_breaker"] and not item["power_entity"]:
            errors[f"{index}.sets_breaker"] = "needs_meter"
        # OPDRACHT-ui-verbruikers-een-lijst §2: planned as kWh per day (a water heater).
        item["plan_mode"] = "energy" if raw.get("plan_mode") == "energy" and item["kind"] not in ("airco", "ev") else "none"
        for key in ("power_w", "kwh_per_day"):
            item[key] = float(raw[key]) if isinstance(raw.get(key), int | float) and raw[key] > 0 else None
        item["ready_at"] = [t[:5] for t in raw.get("ready_at") or [] if isinstance(t, str)][:2]
        item["interruptible"] = (
            bool(raw["interruptible"]) if isinstance(raw.get("interruptible"), bool) else item["kind"] != "boiler_heatpump"
        )
        item["switch_entity"] = raw.get("switch_entity") or None
        item["switch_by_zephyr"] = bool(raw.get("switch_by_zephyr")) and bool(item["switch_entity"])
        if (
            item["switch_entity"]
            and hass.states.get(item["switch_entity"]) is None
            and before.get("switch_entity") != item["switch_entity"]
        ):
            errors[f"{index}.switch_entity"] = "not_found"
        if item["plan_mode"] == "energy" and not item["power_entity"]:
            errors[f"{index}.plan_mode"] = "needs_meter"
        if before.get("by"):
            item["by"] = before["by"]  # Z5: registered by ZEPHYR Control (the panel does not send it)
        items.append(item)
    if check is not None:
        # §1/§2: saving one consumer is not blocked by another (that one is stored as it was).
        errors = {k: v for k, v in errors.items() if int(k.split(".", 1)[0]) in check}
    if errors:
        return {"ok": False, "errors": errors}
    weather = msg.get("weather_entity")
    if weather and (not weather.startswith("weather.") or hass.states.get(weather) is None):
        errors["weather_entity"] = "not_weather"
    if errors:
        return {"ok": False, "errors": errors}
    options = dict(entry.options)
    if not stable:
        options[CONF_EXCLUDED_AIRCOS] = items
    if "weather_entity" in msg:
        if weather:
            options[CONF_WEATHER_ENTITY] = weather
        else:
            options.pop(CONF_WEATHER_ENTITY, None)
    if items:
        options[CONF_EXCLUDED_ENERGY] = items[0]["energy_entity"]
        if items[0]["climate_entity"]:
            options[CONF_EXCLUDED_CLIMATE] = items[0]["climate_entity"]
        else:
            options.pop(CONF_EXCLUDED_CLIMATE, None)
    else:
        options.pop(CONF_EXCLUDED_ENERGY, None)
        options.pop(CONF_EXCLUDED_CLIMATE, None)
    changed = options != dict(entry.options)
    if changed:
        hass.config_entries.async_update_entry(entry, options=options)
    if stable and write_items(hass, entry, items):
        changed = True
    if changed:
        hass.config_entries.async_schedule_reload(entry.entry_id)
    return {"ok": True, "changed": changed, "reload": changed, "aircos": [i["id"] for i in items]}


@websocket_command({vol.Required("type"): "zephyr/price_forecast"})
@callback
def ws_price_forecast(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """How good the price forecast is, per source and day ahead (OPDRACHT-prijsverwachting §2.6)."""
    entry = _entry(hass)
    planner = None if entry is None else entry.runtime_data.planner
    if planner is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR or its planner is not loaded")
        return
    connection.send_result(msg["id"], planner.forecast_panel())


@websocket_command({vol.Required("type"): "zephyr/price_forecast_sources"})
@callback
def ws_price_forecast_sources(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """What can be chosen as the price forecast: sensors with a forecast, DynTarNL and EpexPredictor,
    each with how far ahead it reaches and its measured quality (OPDRACHT-prijsverwachting-bronkeuze)."""
    entry = _entry(hass)
    planner = None if entry is None else entry.runtime_data.planner
    if planner is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR or its planner is not loaded")
        return
    connection.send_result(msg["id"], planner.forecast_candidates())


@websocket_command({vol.Required("type"): "zephyr/price_sources"})
@async_response
async def ws_price_sources(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Price sources found in HA, checked against EnergyZero, with the recommended one (IDEE-prijsbron-automatisch)."""
    from .price_sources import async_check

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], await async_check(hass, entry) or await _sources(hass, entry))


async def _sources(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any]:
    from .price_sources import async_sources

    return await async_sources(hass, entry)


def tariff_country(hass: HomeAssistant, options: Mapping[str, Any], table: Any) -> str:
    """OPDRACHT-tarieven-land-netgebied: the stored country, else that of the chosen supplier, else HA's
    country when it is NL or BE, else NL. Installations from before keep working unchanged."""
    from .const import TARIFF_COUNTRIES

    stored = options.get("tariff_country")
    if stored in TARIFF_COUNTRIES:
        return str(stored)
    supplier = options.get("tariff_supplier")
    if table is not None and supplier:
        country = table.supplier_country(supplier)
        if country in TARIFF_COUNTRIES:
            return str(country)
    return hass.config.country if hass.config.country in TARIFF_COUNTRIES else "NL"


def _curtail_inverters_view(entry: ZephyrConfigEntry) -> list[dict[str, Any]]:
    from .const import CONF_CURTAIL_INVERTERS
    from .core.curtail_inverters import inverters_from_options, roles

    inverters = inverters_from_options(entry.options, CONF_CURTAIL_INVERTERS)
    regulator, _units, _export = roles(inverters)
    return [
        i.as_dict() | {"role": "regulator" if i is regulator else "export_limit" if i.kind == "export_limit" else "unit"} for i in inverters
    ]


@websocket_command(
    {
        vol.Required("type"): "zephyr/curtail/inverters/update",
        vol.Required("inverters"): [
            {
                vol.Optional("id"): str,
                vol.Optional("name", default=""): str,
                vol.Required("kind"): vol.In(["limit", "switch", "export_limit"]),
                vol.Required("entity"): str,
                vol.Optional("rated_w"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100000))),
                vol.Optional("switch_entity"): vol.Any(None, str),
                vol.Optional("min_w"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=2000))),
            }
        ],
    }
)
@require_admin
@callback
def ws_curtail_inverters_update(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The inverters ZEPHYR curtails (Instellingen → Zon → Afknijpen); one reload.

    A limit needs a number entity and, for the regulator, its rated power; a switch a switch entity."""
    from .const import CONF_CURTAIL_INVERTERS

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    errors: dict[str, str] = {}
    items: list[dict[str, Any]] = []
    used: set[str] = set()
    from .core.curtail_inverters import inverters_from_options

    # REVIEW-audit-consistentie A1: an entity stored before and gone from HA since does not block
    # saving the list (to remove or mend that inverter, or another one); only one chosen now must exist.
    kept = {e for i in inverters_from_options(entry.options) for e in (i.entity, i.switch_entity) if e}
    for index, raw in enumerate(msg["inverters"]):
        ident = raw.get("id") or ""
        if not ident or ident in used:
            ident = next(
                f"inverter_{n}"
                for n in range(1, 100)
                if f"inverter_{n}" not in used and f"inverter_{n}" not in {r.get("id") for r in msg["inverters"]}
            )
        used.add(ident)
        domain = "number" if raw["kind"] == "limit" else "switch"
        entity = raw["entity"]
        if not entity.startswith(f"{domain}."):
            errors[f"{index}.entity"] = f"not_{domain}"
        elif hass.states.get(entity) is None and entity not in kept:
            errors[f"{index}.entity"] = "not_found"
        rated = raw.get("rated_w") or None
        if raw["kind"] == "limit" and not rated:
            errors[f"{index}.rated_w"] = "required"  # a % needs the rated power
        item = {"id": ident, "name": raw.get("name", ""), "kind": raw["kind"], "entity": entity, "rated_w": rated}
        # OPDRACHT-omvormer-begrenzing-plus-aan-uit §3.1: a limit may have its on/off switch too.
        switch = raw.get("switch_entity") or None
        if switch is not None and raw["kind"] == "limit":
            if not switch.startswith("switch."):
                errors[f"{index}.switch_entity"] = "not_switch"
            elif hass.states.get(switch) is None and switch not in kept:
                errors[f"{index}.switch_entity"] = "not_found"
            item["switch_entity"] = switch
            if raw.get("min_w"):
                item["min_w"] = raw["min_w"]
        items.append(item)
    if errors:
        connection.send_result(msg["id"], {"ok": False, "errors": errors})
        return
    options = dict(entry.options)
    changed = options.get(CONF_CURTAIL_INVERTERS) != items
    if items:
        options[CONF_CURTAIL_INVERTERS] = items
    else:
        options.pop(CONF_CURTAIL_INVERTERS, None)
    if changed:
        hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], {"ok": True, "changed": changed, "reload": changed, "inverters": [i["id"] for i in items]})
