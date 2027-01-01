"""Websocket: one list of consumers (OPDRACHT-ui-verbruikers-een-lijst, step 1).

The panel sees appliances (config subentries, learned per run) and large consumers (the list
in the options, learned per hour) as one list with a kind and four choices: plan, from the
battery, forecast and grid. Until the storage is merged (step 3) each consumer lives in one of
the two stores; a change of ``plan_mode`` between ``run`` and the others moves it to the other
store (a new id; what was learned starts over, as the panel says).
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import async_response, require_admin, websocket_command
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant, callback

from .core.aircos import breaker_value
from .core.devices import FLOORS as DEVICE_FLOORS
from .ws_common import _entry

if TYPE_CHECKING:
    from . import ZephyrConfigEntry

APPLIANCE_KINDS: Final = ("dishwasher", "washer", "dryer_heat_pump", "dryer_condenser")
"""Kinds learned per run: always in the appliance store."""
LARGE_KINDS: Final = ("airco", "heat_pump", "ev", "quooker", "boiler_electric", "boiler_heatpump")
"""Kinds learned per hour: always in the list of large consumers."""
KINDS: Final = (*APPLIANCE_KINDS, *LARGE_KINDS, "other")
PLAN_MODES: Final = ("none", "run", "energy", "external")
FORECASTS: Final = ("learn", "outdoor", "irregular")
FLOORS: Final = DEVICE_FLOORS  # OPDRACHT-verbruiker-plaats-niet-opgeslagen-en-kelder: one list, with *Kelder*

DEFAULTS: Final[dict[str, dict[str, Any]]] = {
    **{
        kind: {
            "plan_mode": "run",
            "not_from_battery": False,
            "excluded_modes": [],
            "forecast": "learn",
            "time_mode": "cheapest",
            "sets_breaker": None,
        }
        for kind in APPLIANCE_KINDS
    },
    "airco": {"plan_mode": "none", "not_from_battery": True, "excluded_modes": ["heat"], "forecast": "outdoor", "sets_breaker": None},
    "heat_pump": {"plan_mode": "none", "not_from_battery": False, "excluded_modes": [], "forecast": "outdoor", "sets_breaker": None},
    "ev": {"plan_mode": "external", "not_from_battery": True, "excluded_modes": [], "forecast": "irregular", "sets_breaker": None},
    "quooker": {"plan_mode": "none", "not_from_battery": False, "excluded_modes": [], "forecast": "learn", "sets_breaker": None},
    "boiler_electric": {
        "plan_mode": "energy",
        "not_from_battery": False,
        "excluded_modes": [],
        "forecast": "learn",
        "sets_breaker": None,
        "interruptible": True,
        "ready_at": [],
    },
    "boiler_heatpump": {
        "plan_mode": "energy",
        "not_from_battery": False,
        "excluded_modes": [],
        "forecast": "learn",
        "sets_breaker": None,
        "interruptible": False,
        "ready_at": [],
    },
    "other": {"plan_mode": "none", "not_from_battery": False, "excluded_modes": [], "forecast": "learn", "sets_breaker": None},
}
"""The standard of each kind (``kinds`` in ``zephyr/consumers``); every choice stays open."""

_HHMM = vol.Match(r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$")


def _is_appliance(kind: str, plan_mode: str) -> bool:
    """The store a consumer belongs in: per run → the appliances."""
    return kind in APPLIANCE_KINDS or (kind == "other" and plan_mode == "run")


def _forecast(temperature: bool, irregular: bool | None, kind: str) -> str:
    if temperature:
        return "outdoor"
    if irregular if irregular is not None else kind == "ev":
        return "irregular"
    return "learn"


def _needs(entities: dict[str, Any], weather: str | None) -> dict[str, list[str]]:
    """What is missing for a choice (the panel greys it out)."""
    out: dict[str, list[str]] = {}
    if not entities.get("power"):
        out["plan_mode.run"] = ["power_meter"]
        out["sets_breaker"] = ["power_meter"]
    if not entities.get("energy"):
        out["plan_mode.none"] = ["energy_meter"]
        out["plan_mode.external"] = ["energy_meter"]
    energy = [*([] if entities.get("power") else ["power_meter"]), *([] if entities.get("energy") else ["energy_meter"])]
    if energy:
        out["plan_mode.energy"] = energy
    outdoor = [*([] if entities.get("energy") else ["energy_meter"]), *([] if weather else ["weather"])]
    if outdoor:
        out["forecast.outdoor"] = outdoor
    if not entities.get("climate"):
        out["excluded_modes"] = ["climate_entity"]
    return out


def consumers_view(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any]:
    """``zephyr/consumers``: both stores as one list, plus the standard of each kind."""
    from .ws_settings import _weather_view

    weather_view = _weather_view(hass, entry)
    weather = weather_view["used"]
    house = entry.runtime_data.house
    manager = entry.runtime_data.appliances
    out: list[dict[str, Any]] = []
    rows = _consumer_rows(hass, entry, weather)
    by_id = {r["id"]: r for r in rows}
    # OPDRACHT-verbruikers-dubbel-herkennen §2: two large consumers on one device; one is counted.
    from .consumer_store import consumer_doubles_of
    from .control_loads import control_loaded

    for dropped, kept in consumer_doubles_of(hass, entry).items():
        if dropped in by_id and kept in by_id:
            by_id[kept]["duplicate"] = by_id[kept]["duplicate"] or {"id": dropped, "name": by_id[dropped]["name"]}
            by_id[dropped]["duplicate"] = by_id[dropped]["duplicate"] or {"id": kept, "name": by_id[kept]["name"]}
            by_id[dropped]["counted"] = False
    gone = not control_loaded(hass)
    for row in rows:
        row["control_gone"] = bool(row.get("by")) and gone
    merged = merged_pairs(entry, set(by_id))
    doubles = {a: c.id for a, c in manager.doubles().items() if c.id in by_id} if manager is not None else {}
    if manager is not None:
        washers = [a.id for a in manager.appliances.values() if a.kind == "washer"]
        for a in manager.appliances.values():
            floor = house.floor_of(a.id, a.kind) if house is not None else None
            entities: dict[str, Any] = {
                "power": a.power_entity,
                # OPDRACHT-verbruikers-apparaat-energiesensor-en-opslaan §1: shown and kept.
                "energy": a.energy_entity,
                "extra_energy": [],
                "extra_power": [],
                "voltage": None,
                "climate": None,
                "switch": None,
            }
            after = a.after_washer_id or (washers[0] if a.after_washer and len(washers) == 1 else None)
            out.append(
                {
                    "id": a.id,
                    "store": "appliance",
                    "name": a.name,
                    "kind": a.kind,
                    "entities": entities,
                    "plan_mode": a.plan_mode,
                    "not_from_battery": False,
                    "excluded_modes": [],
                    "forecast": "learn",
                    # OPDRACHT-verbruiker-automaat-sets-opslaan §2: kept for an appliance too.
                    "sets_breaker": breaker_value(a.sets_breaker),
                    "floor": floor,
                    "outside": floor == "outside",
                    **a.when(),
                    "after_washer": after if a.after_washer else None,
                    "learned": {"runs": a.counted_runs, "days": 0},
                    "run_kwh": a.run_kwh,
                    "run_minutes": a.run_minutes,
                    "duration_entity": a.duration_entity,
                    "profile": _profile_view(a),
                    "learned_power_w": None,
                    "learned_kwh_day": None,
                    "full_today": False,
                    "max_power_w": None,
                    "by": None,
                    "merged_with": None,
                    "duplicate": None,
                    "counted": True,
                    "control_gone": False,
                    "needs": _needs(entities, weather),
                }
            )
            row = out[-1]
            other = by_id.get(merged.get(a.id, ""))
            if other is not None:
                # One consumer per run with the choices of the large consumer (both keep what they learned).
                for key in MERGED_FIELDS:
                    row[key] = other.get(key)
                row["entities"] = {
                    **entities,
                    **{k: other["entities"][k] for k in ("energy", "extra_energy", "extra_power", "voltage", "climate")},
                }
                row["learned"] = {"runs": a.counted_runs, "days": other["learned"]["days"]}
                row["merged_with"] = other["id"]
                row["needs"] = _needs(row["entities"], weather)
            elif a.id in doubles and doubles[a.id] not in merged.values():
                twin = by_id[doubles[a.id]]
                row["duplicate"] = {"id": twin["id"], "name": twin["name"]}
                twin["duplicate"] = {"id": a.id, "name": a.name}
    out.extend(r for r in rows if r["id"] not in merged.values())
    order = entry.runtime_data.house.consumer_order if entry.runtime_data.house is not None else {"groups": [], "items": {}}
    # Audit 5.3: the weather choice lives in this list now ({chosen, used}; chosen None = automatic).
    return {"consumers": out, "kinds": DEFAULTS, "weather_entity": weather, "weather": weather_view, "order": order}


MERGED_FIELDS: Final = (
    "not_from_battery",
    "excluded_modes",
    "forecast",
    "sets_breaker",
    "heating_limit_c",
    "cooling_limit_c",
    "can_cool",
    "outdoor_entity",
    "max_power_w",
)
"""What a merged appliance shows (and stores) of its large consumer."""


def merged_pairs(entry: ZephyrConfigEntry, consumers: set[str] | None = None) -> dict[str, str]:
    """Appliance id → id of the large consumer merged into it (only while that one exists)."""
    from .const import CONF_APPLIANCE_MERGED
    from .consumer_store import appliance_subentries, consumer_items

    known = consumers if consumers is not None else {str(i.get("id")) for i in consumer_items(entry)}
    out: dict[str, str] = {}
    for sub in appliance_subentries(entry):
        other = sub.data.get(CONF_APPLIANCE_MERGED)
        if isinstance(other, str) and other in known and other not in out.values():
            out[sub.subentry_id] = other
    return out


def _consumer_rows(hass: HomeAssistant, entry: ZephyrConfigEntry, weather: str | None) -> list[dict[str, Any]]:
    """The large consumers as rows of the list."""
    from .ws_settings import _aircos_view

    temperature = entry.runtime_data.temperature_use
    out: list[dict[str, Any]] = []
    for item in _aircos_view(hass, entry):
        learned = (temperature.learned.get(item["id"]) or {}) if temperature is not None else {}
        entities = {
            "power": item.get("power_entity"),
            "energy": item.get("energy_entity"),
            "extra_energy": [e for e in item.get("energy_entities") or [] if e != item.get("energy_entity")],
            "extra_power": list(item.get("extra_power") or []),
            "voltage": item.get("voltage_entity"),
            "climate": item.get("climate_entity"),
            "switch": item.get("switch_entity"),
        }
        kind = item.get("kind") or "airco"
        boilers = entry.runtime_data.boilers
        out.append(
            {
                "id": item["id"],
                "store": "consumer",
                "name": item.get("name") or "",
                "kind": kind,
                "entities": entities,
                "plan_mode": "external" if kind == "ev" else item.get("plan_mode") or "none",
                "not_from_battery": bool(item.get("not_from_battery")),
                "excluded_modes": list(item.get("excluded_modes") or []),
                "forecast": _forecast(bool(item.get("temperature")), item.get("irregular"), kind),
                "sets_breaker": breaker_value(item.get("sets_breaker")),
                "floor": item.get("floor"),
                "outside": item.get("floor") == "outside",
                "heating_limit_c": item.get("heating_limit_c"),
                "cooling_limit_c": item.get("cooling_limit_c"),
                "can_cool": item.get("can_cool"),
                "outdoor_entity": item.get("outdoor_entity"),
                "time_mode": None,
                "time": None,
                "time_from": None,
                "after_washer": None,
                "learned": {"runs": 0, "days": len(learned.get("days") or {})},
                "learned_power_w": boilers.learned_power_w(item["id"]) if boilers is not None else None,
                "learned_kwh_day": boilers.learned_kwh_day(item["id"]) if boilers is not None else None,
                # Its tank was found full on its day going on (switched on, took nothing): done until its next day.
                "full_today": boilers.full_today(item["id"]) if boilers is not None else False,
                "power_w": item.get("power_w"),
                "kwh_per_day": item.get("kwh_per_day"),
                "ready_at": list(item.get("ready_at") or []),
                "interruptible": item.get("interruptible", True),
                "switch_by_zephyr": bool(item.get("switch_by_zephyr")),
                "max_power_w": item.get("max_power_w"),
                "by": item.get("by"),
                "also_appliance": item.get("also_appliance"),
                "meter_warning": item.get("meter_warning"),
                "merged_with": None,
                "duplicate": None,
                "counted": True,
                "control_gone": False,
                "needs": _needs(entities, weather),
                # §3: chosen sensors that are not (any longer) in Home Assistant.
                "missing_entities": _missing(hass, entities),
            }
        )
    return out


def _extra_power_errors(hass: HomeAssistant, aircos: list[dict[str, Any]], own: int | None, extra: list[str]) -> dict[str, str]:
    """#888: an extra power meter must measure power (W or kW) and not belong to another consumer
    (its power would count twice)."""
    from .core.aircos import meter_kind

    taken = {
        e
        for i, item in enumerate(aircos)
        if i != own
        for e in (
            item.get("power_entity"),
            item.get("energy_entity"),
            *(item.get("energy_entities") or []),
            *(item.get("extra_power") or []),
        )
        if e
    }
    for entity in extra:
        state = hass.states.get(entity)
        if entity in taken:
            return {"entities.extra_power": "in_use"}
        if state is not None and meter_kind(state.attributes.get("unit_of_measurement"), state.attributes.get("device_class")) != "power":
            return {"entities.extra_power": "not_power"}
    return {}


def _missing(hass: HomeAssistant, entities: Mapping[str, Any]) -> list[str]:
    """The keys of ``entities`` whose entity does not exist (``extra_energy.N`` / ``extra_power.N`` for the extras)."""
    out = [key for key, value in entities.items() if isinstance(value, str) and value and hass.states.get(value) is None]
    for key in ("extra_energy", "extra_power"):
        out += [f"{key}.{n}" for n, e in enumerate(entities.get(key) or []) if e and hass.states.get(e) is None]
    return out


@websocket_command({vol.Required("type"): "zephyr/consumers"})
@callback
def ws_consumers(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], consumers_view(hass, entry))


CONSUMER_SCHEMA: Final = {
    vol.Optional("id"): vol.Any(None, str),
    vol.Optional("name"): str,
    vol.Required("kind"): vol.In(KINDS),
    vol.Optional("entities"): {
        vol.Optional("power"): vol.Any(None, str),
        vol.Optional("energy"): vol.Any(None, str),
        vol.Optional("extra_energy"): [str],
        vol.Optional("extra_power"): [str],
        vol.Optional("voltage"): vol.Any(None, str),
        vol.Optional("climate"): vol.Any(None, str),
        vol.Optional("switch"): vol.Any(None, str),
    },
    vol.Optional("plan_mode"): vol.In(PLAN_MODES),
    vol.Optional("not_from_battery"): bool,
    vol.Optional("excluded_modes"): [str],
    vol.Optional("forecast"): vol.In(FORECASTS),
    # #646: a phase, ``all``, or the phases as a list (two phases of a 3-phase group).
    vol.Optional("sets_breaker"): vol.Any(None, vol.In(["L1", "L2", "L3", "all"]), [vol.In(["L1", "L2", "L3", "all"])]),
    vol.Optional("floor"): vol.Any(None, vol.In(FLOORS)),
    vol.Optional("heating_limit_c"): vol.All(vol.Coerce(float), vol.Range(min=10, max=22)),
    vol.Optional("cooling_limit_c"): vol.All(vol.Coerce(float), vol.Range(min=18, max=28)),
    vol.Optional("outdoor_entity"): vol.Any(None, str),
    vol.Optional("time_mode"): vol.Any(None, vol.In(("ready", "start", "cheapest"))),
    vol.Optional("time"): vol.Any(None, "", _HHMM),
    vol.Optional("time_from"): vol.Any(None, "", _HHMM),
    vol.Optional("after_washer"): vol.Any(None, str),
    # IDEE-apparaat-zonder-vermogenssensor: a run's energy and duration (empty: the kind's profile).
    vol.Optional("run_kwh"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0.01, max=20))),
    vol.Optional("run_minutes"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=1, max=24 * 60))),
    # OPDRACHT-apparaat-duur: an entity with the chosen program's duration (read when planning).
    vol.Optional("duration_entity"): vol.Any(None, str),
    vol.Optional("power_w"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=20000))),
    vol.Optional("kwh_per_day"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=200))),
    vol.Optional("ready_at"): vol.All([_HHMM], vol.Length(max=2)),
    vol.Optional("interruptible"): bool,
    vol.Optional("switch_by_zephyr"): bool,
}


def _stored_aircos(entry: ZephyrConfigEntry) -> list[dict[str, Any]]:
    """The stored list of large consumers in the form ``apply_aircos`` takes."""
    from .const import CONF_EXCLUDED_AIRCOS

    stored = entry.options.get(CONF_EXCLUDED_AIRCOS)
    return [dict(i) for i in stored if isinstance(i, dict)] if isinstance(stored, list) else []


def _to_airco(item: dict[str, Any], before: dict[str, Any]) -> dict[str, Any]:
    """A consumer from the panel as an entry of the list of large consumers (absent: as before)."""
    entities = item.get("entities") or {}
    out = {k: v for k, v in before.items() if k != "by"}
    out["kind"] = item["kind"]
    if "id" in before:
        out["id"] = before["id"]
    if "name" in item:
        out["name"] = item["name"]
    for key, field in (
        ("power", "power_entity"),
        ("energy", "energy_entity"),
        ("voltage", "voltage_entity"),
        ("climate", "climate_entity"),
    ):
        if key in entities:
            out[field] = entities[key]
    if "extra_energy" in entities or "energy" in entities:
        energy = out.get("energy_entity")
        extra = entities.get("extra_energy", [e for e in before.get("energy_entities") or [] if e != before.get("energy_entity")])
        out["energy_entities"] = [e for e in [energy, *extra] if e]
    if "extra_power" in entities or "power" in entities:
        # #888: more power meters of the same consumer, never the main meter twice.
        power = out.get("power_entity", before.get("power_entity"))
        extra_power = entities.get("extra_power", before.get("extra_power") or [])
        out["extra_power"] = list(dict.fromkeys(e for e in extra_power if e and e != power))
    if "sets_breaker" in item:
        out["sets_breaker"] = breaker_value(item["sets_breaker"])
    for key in (
        "not_from_battery",
        "excluded_modes",
        "floor",
        "heating_limit_c",
        "cooling_limit_c",
        "outdoor_entity",
        "power_w",
        "kwh_per_day",
        "ready_at",
        "interruptible",
        "switch_by_zephyr",
    ):
        if key in item:
            out[key] = item[key]
    if "switch" in entities:
        out["switch_entity"] = entities["switch"]
    if "plan_mode" in item:
        out["plan_mode"] = "energy" if item["plan_mode"] == "energy" else "none"
    if "forecast" in item:
        out["temperature"] = item["forecast"] == "outdoor"
        out["irregular"] = item["forecast"] == "irregular"
    return out


def _profile_view(appliance: Any) -> dict[str, Any]:
    """The run the planner counts with: kWh, minutes, and where it comes from (learned, filled, default)."""
    profile = appliance.profile()
    return {"kwh": round(sum(profile) / 60000, 2), "minutes": len(profile), "source": appliance.profile_source}


def _appliance_data(item: dict[str, Any], before: dict[str, Any]) -> dict[str, Any]:
    """A consumer from the panel as the data of an appliance subentry (absent: as before)."""
    from .const import (
        CONF_APPLIANCE_AFTER_WASH,
        CONF_APPLIANCE_DURATION,
        CONF_APPLIANCE_ENERGY,
        CONF_APPLIANCE_FROM,
        CONF_APPLIANCE_KIND,
        CONF_APPLIANCE_NAME,
        CONF_APPLIANCE_PARTS,
        CONF_APPLIANCE_PLANNABLE,
        CONF_APPLIANCE_POWER,
        CONF_APPLIANCE_RUN_KWH,
        CONF_APPLIANCE_RUN_MINUTES,
        CONF_APPLIANCE_SETS_BREAKER,
        CONF_APPLIANCE_TIME,
        CONF_APPLIANCE_TIME_FROM,
        CONF_APPLIANCE_TIME_MODE,
        CONF_APPLIANCE_UNTIL,
    )

    data = dict(before)
    data[CONF_APPLIANCE_KIND] = item["kind"]
    if "name" in item:
        data[CONF_APPLIANCE_NAME] = item["name"].strip()
    entities = item.get("entities") or {}
    if "power" in entities:
        if entities["power"]:
            data[CONF_APPLIANCE_POWER] = entities["power"]
        else:
            data.pop(CONF_APPLIANCE_POWER, None)
    if "energy" in entities:
        if entities["energy"]:
            data[CONF_APPLIANCE_ENERGY] = entities["energy"]
        else:
            data.pop(CONF_APPLIANCE_ENERGY, None)
    if "sets_breaker" in item:
        # §2: on the sets' breaker (a phase, ``all``, or two phases); only with a power sensor.
        breaker = breaker_value(item["sets_breaker"]) if data.get(CONF_APPLIANCE_POWER) else None
        if breaker:
            data[CONF_APPLIANCE_SETS_BREAKER] = breaker
        else:
            data.pop(CONF_APPLIANCE_SETS_BREAKER, None)
    if item["kind"] == "other":
        data[CONF_APPLIANCE_PLANNABLE] = item.get("plan_mode", "run" if data.get(CONF_APPLIANCE_PLANNABLE) else "none") == "run"
    if item.get("time_mode"):
        data[CONF_APPLIANCE_TIME_MODE] = item["time_mode"]
        time = item.get("time") or ""
        if item["time_mode"] == "cheapest" or not time:
            data.pop(CONF_APPLIANCE_TIME, None)
        else:
            data[CONF_APPLIANCE_TIME] = time if len(time) == 8 else f"{time}:00"
        if item["time_mode"] != "ready":
            data.pop(CONF_APPLIANCE_TIME_FROM, None)  # *Niet vóór* only goes with *Klaar om*
        # The time mode replaces the parts of the day and the window (kept until step 3 is not needed).
        for key in (CONF_APPLIANCE_PARTS, CONF_APPLIANCE_FROM, CONF_APPLIANCE_UNTIL):
            data.pop(key, None)
    if "time_from" in item and data.get(CONF_APPLIANCE_TIME_MODE) == "ready":
        # OPDRACHT-apparaat-niet-voor-backend: *Niet vóór* (empty or null: from now).
        not_before = item["time_from"] or ""
        if not_before:
            data[CONF_APPLIANCE_TIME_FROM] = not_before if len(not_before) == 8 else f"{not_before}:00"
        else:
            data.pop(CONF_APPLIANCE_TIME_FROM, None)
    if "after_washer" in item:
        if item["after_washer"]:
            data[CONF_APPLIANCE_AFTER_WASH] = item["after_washer"]
        else:
            data.pop(CONF_APPLIANCE_AFTER_WASH, None)
    for key, conf in (
        ("run_kwh", CONF_APPLIANCE_RUN_KWH),
        ("run_minutes", CONF_APPLIANCE_RUN_MINUTES),
        ("duration_entity", CONF_APPLIANCE_DURATION),
    ):
        if key in item:
            if item[key]:
                data[conf] = item[key]
            else:
                data.pop(conf, None)
    return data


@websocket_command({vol.Required("type"): "zephyr/consumers/weather", vol.Required("weather_entity"): vol.Any(None, str)})
@require_admin
@callback
def ws_consumers_weather(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The weather forecast for the outdoor temperature (None or "" = automatic: the first weather
    entity). Audit 5.3: before, only the old air-conditioner list could set it. ``{ok, errors}`` or
    ``{ok, changed, reload}``."""
    from .const import CONF_WEATHER_ENTITY

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    weather = msg["weather_entity"] or None
    if weather and (not weather.startswith("weather.") or hass.states.get(weather) is None):
        connection.send_result(msg["id"], {"ok": False, "errors": {"weather_entity": "not_weather"}})
        return
    options = {k: v for k, v in entry.options.items() if k != CONF_WEATHER_ENTITY}
    if weather:
        options[CONF_WEATHER_ENTITY] = weather
    changed = options != dict(entry.options)
    if changed:
        hass.config_entries.async_update_entry(entry, options=options)  # the update listener reloads
    connection.send_result(msg["id"], {"ok": True, "changed": changed, "reload": changed})


@websocket_command(
    {
        vol.Required("type"): "zephyr/consumers/update",
        vol.Required("consumer"): CONSUMER_SCHEMA,
        vol.Optional("weather_entity"): vol.Any(None, str),
    }
)
@require_admin
@callback
def ws_consumers_update(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Store one consumer (new without ``id``). A field not sent keeps its value. ``{ok, errors}``
    with ``errors[<field>] = <code>``, or ``{ok, id, moved, reload}``; one reload."""
    from .const import CONF_APPLIANCE_ENERGY, CONF_APPLIANCE_NAME, CONF_APPLIANCE_POWER, SUBENTRY_APPLIANCE
    from .consumer_store import ROLE_APPLIANCE, appliance_subentries, consumer_items
    from .core.appliances import name_error
    from .ws_settings import apply_aircos

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    item = dict(msg["consumer"])
    ident = item.get("id") or None
    # Step 3: every consumer is a subentry; its role (appliance or large consumer) changes in place.
    appliances = {s.subentry_id: s for s in appliance_subentries(entry)}
    aircos = consumer_items(entry)
    in_aircos = next((i for i, a in enumerate(aircos) if a.get("id") == ident), None)
    if ident is not None and ident not in appliances and in_aircos is None:
        connection.send_error(msg["id"], "not_found", f"Unknown consumer {ident}")
        return
    if in_aircos is not None and aircos[in_aircos].get("by"):
        connection.send_result(msg["id"], {"ok": False, "errors": {"id": "owned_by_control"}})
        return
    kind = item["kind"]
    sub = appliances.get(ident) if ident is not None else None
    was_appliance = sub is not None
    if "plan_mode" not in item:
        if kind in LARGE_KINDS or kind in APPLIANCE_KINDS:
            item["plan_mode"] = DEFAULTS[kind]["plan_mode"]
        elif was_appliance:
            item["plan_mode"] = "run" if (kind != "other" or (sub is not None and sub.data.get("plannable"))) else "none"
        else:
            item["plan_mode"] = DEFAULTS[kind]["plan_mode"] if ident is None else ("external" if kind == "ev" else "none")
    if item["plan_mode"] == "run" and kind in LARGE_KINDS:
        connection.send_result(msg["id"], {"ok": False, "errors": {"plan_mode": "not_for_kind"}})
        return
    if item["plan_mode"] == "energy" and kind in ("airco", "ev", *APPLIANCE_KINDS):
        connection.send_result(msg["id"], {"ok": False, "errors": {"plan_mode": "not_for_kind"}})
        return
    if item["plan_mode"] == "external" and kind != "ev":
        connection.send_result(msg["id"], {"ok": False, "errors": {"plan_mode": "not_for_kind"}})
        return
    to_appliance = _is_appliance(kind, item["plan_mode"]) or (kind == "other" and was_appliance and item["plan_mode"] == "none")
    partner = merged_pairs(entry).get(ident or "")
    if partner is not None and not to_appliance:
        # Merged: it stays one consumer per run (split it first by removing it and adding it again).
        connection.send_result(msg["id"], {"ok": False, "errors": {"plan_mode": "merged"}})
        return
    entities = item.get("entities") or {}
    errors: dict[str, str] = {}
    for key, entity in entities.items():
        for e in entity if isinstance(entity, list) else [entity]:
            if e and hass.states.get(e) is None:
                errors[f"entities.{key}"] = "not_found"
    if not errors and entities.get("extra_power") and not to_appliance:
        errors.update(_extra_power_errors(hass, aircos, in_aircos, entities["extra_power"]))
    if errors:
        connection.send_result(msg["id"], {"ok": False, "errors": errors})
        return
    moved = False
    if to_appliance:
        before = dict(sub.data) if sub is not None else {}
        if not was_appliance and in_aircos is not None:
            # From the large consumers: its meter becomes the plug (power), the rest starts over.
            old = aircos[in_aircos]
            before = {
                CONF_APPLIANCE_NAME: old.get("name") or "",
                **({CONF_APPLIANCE_POWER: old["power_entity"]} if old.get("power_entity") else {}),
                **({CONF_APPLIANCE_ENERGY: old["energy_entity"]} if old.get("energy_entity") else {}),
            }
        data = _appliance_data(item, before)
        # IDEE-apparaat-zonder-vermogenssensor: planned per run without a meter is allowed; the run
        # then uses the filled-in (or the kind's) profile and counts half on top of the house profile.
        name = str(data.get(CONF_APPLIANCE_NAME) or (sub.title if sub is not None else "")).strip()
        others = [str(s.data.get(CONF_APPLIANCE_NAME) or s.title) for k, s in appliances.items() if k != ident]
        error = name_error(name, others)
        if error is not None:
            connection.send_result(msg["id"], {"ok": False, "errors": {"name": error}})
            return
        data[CONF_APPLIANCE_NAME] = name
        if sub is not None:
            if partner is not None:
                errors = _update_partner(hass, entry, aircos, partner, item)
                if errors:
                    connection.send_result(msg["id"], {"ok": False, "errors": errors})
                    return
            if data != dict(sub.data) or name != sub.title:
                hass.config_entries.async_update_subentry(entry, sub, data=data, title=name)
            new_id = sub.subentry_id
        elif in_aircos is not None and ident is not None and ident in entry.subentries:
            # A large consumer becomes an appliance: the same subentry, the same id (step 3).
            rest = [a for i, a in enumerate(aircos) if i != in_aircos]
            former = entry.subentries[ident]
            hass.config_entries.async_update_subentry(entry, former, data={**data, "role": ROLE_APPLIANCE}, title=name)
            result = apply_aircos(hass, entry, rest, {}, check=set())
            if not result["ok"]:
                hass.config_entries.async_update_subentry(entry, entry.subentries[ident], data=dict(former.data), title=former.title)
                connection.send_result(msg["id"], {"ok": False, "errors": result["errors"]})
                return
            new_id = ident
            moved = True
        else:
            subentry = ConfigSubentry(data=MappingProxyType(data), subentry_type=SUBENTRY_APPLIANCE, title=name, unique_id=None)
            hass.config_entries.async_add_subentry(entry, subentry)
            new_id = subentry.subentry_id
    else:
        before = aircos[in_aircos] if in_aircos is not None else {}
        if sub is not None:
            before = {
                "name": sub.data.get(CONF_APPLIANCE_NAME) or sub.title,
                "power_entity": sub.data.get(CONF_APPLIANCE_POWER),
                **({"energy_entity": sub.data[CONF_APPLIANCE_ENERGY]} if sub.data.get(CONF_APPLIANCE_ENERGY) else {}),
            }
        new = _to_airco(item, before)
        if not new.get("energy_entity"):
            connection.send_result(msg["id"], {"ok": False, "errors": {"entities.energy": "needs_meter"}})
            return
        if in_aircos is None:
            new.pop("id", None)
            if sub is not None:
                new["id"] = sub.subentry_id  # an appliance becomes a large consumer: the same id (step 3)
            aircos.append(new)
            index = len(aircos) - 1
        else:
            aircos[in_aircos] = new
            index = in_aircos
        result = apply_aircos(hass, entry, aircos, msg, check={index})
        if not result["ok"]:
            prefix = f"{index}."
            mapped = {
                (k[len(prefix) :] if k.startswith(prefix) else k)
                .replace("energy_entity", "entities.energy")
                .replace("power_entity", "entities.power")
                .replace("climate_entity", "entities.climate"): v
                for k, v in result["errors"].items()
            }
            connection.send_result(msg["id"], {"ok": False, "errors": mapped})
            return
        new_id = result["aircos"][index]
        moved = sub is not None
    if "floor" in item:
        # OPDRACHT-verbruiker-plaats-niet-opgeslagen-en-kelder §2: one source for the place of
        # every consumer (appliance or large), for both ids of a merged row; None: the default.
        _set_floor(hass, entry, [i for i in (new_id, ident, partner) if i], item["floor"])
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True, "id": new_id, "moved": moved, "reload": True})


def _set_floor(hass: HomeAssistant, entry: ZephyrConfigEntry, ids: list[str], floor: str | None) -> None:
    house = entry.runtime_data.house
    if house is None:
        return
    for ident in dict.fromkeys(ids):
        if floor is None:
            house.floors.pop(ident, None)
        else:
            house.floors[ident] = floor
    hass.async_create_task(house.async_save(), "zephyr: save the place of a consumer")


PARTNER_KEYS: Final = (
    "not_from_battery",
    "excluded_modes",
    "forecast",
    "sets_breaker",
    "heating_limit_c",
    "cooling_limit_c",
    "outdoor_entity",
)


def _update_partner(
    hass: HomeAssistant, entry: ZephyrConfigEntry, aircos: list[dict[str, Any]], partner: str, item: dict[str, Any]
) -> dict[str, str]:
    """The choices of a merged appliance that its large consumer holds; ``{}`` when stored."""
    from .ws_settings import apply_aircos

    index = next((i for i, a in enumerate(aircos) if a.get("id") == partner), None)
    if index is None:
        return {}
    before = aircos[index]
    entities = {k: v for k, v in (item.get("entities") or {}).items() if k in ("energy", "extra_energy", "voltage", "climate")}
    part: dict[str, Any] = {k: item[k] for k in PARTNER_KEYS if k in item}
    if not part and not entities:
        return {}
    part["kind"] = before.get("kind") or "other"
    if entities:
        part["entities"] = entities
    new = _to_airco(part, before)
    if not new.get("energy_entity"):
        return {"entities.energy": "needs_meter"}
    aircos = [*aircos[:index], new, *aircos[index + 1 :]]
    result = apply_aircos(hass, entry, aircos, {}, check={index})
    if result["ok"]:
        return {}
    prefix = f"{index}."
    return {
        (k[len(prefix) :] if k.startswith(prefix) else k)
        .replace("energy_entity", "entities.energy")
        .replace("climate_entity", "entities.climate"): v
        for k, v in result["errors"].items()
    }


@websocket_command(
    {
        vol.Required("type"): "zephyr/consumers/order",
        vol.Required("groups"): vol.All([str], vol.Length(max=50)),
        vol.Required("items"): vol.Schema({str: vol.All([str], vol.Length(max=200))}),
    }
)
@require_admin
@async_response
async def ws_consumers_order(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """OPDRACHT-verbruikers-volgorde-opslaan: store the order of the groups and the consumers in
    them, as sent (the panel skips what it does not know). Display only: no reload."""
    entry = _entry(hass)
    if entry is None or entry.runtime_data.house is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    await entry.runtime_data.house.async_set_consumer_order(msg["groups"], msg["items"])
    connection.send_result(msg["id"], {"ok": True})


@websocket_command({vol.Required("type"): "zephyr/consumers/merge", vol.Required("appliance_id"): str, vol.Required("consumer_id"): str})
@require_admin
@callback
def ws_consumers_merge(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """*Merge* (``consumers.duplicate``): the large consumer on the same meter as an appliance goes
    into it: one consumer per run with the large consumer's choices. Both stay stored (each keeps
    what it learned: runs and hourly profile), so counting once goes on as before. Errors:
    ``not_found``, ``owned_by_control``, ``not_duplicate``, ``merged``."""
    from .const import CONF_APPLIANCE_MERGED
    from .consumer_store import appliance_subentries, consumer_items

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    appliance, consumer = msg["appliance_id"], msg["consumer_id"]
    sub = next((s for s in appliance_subentries(entry) if s.subentry_id == appliance), None)
    found = next((c for c in consumer_items(entry) if c.get("id") == consumer), None)
    errors: dict[str, str] = {}
    pairs = merged_pairs(entry)
    manager = entry.runtime_data.appliances
    if sub is None:
        errors["appliance_id"] = "not_found"
    elif found is None:
        errors["consumer_id"] = "not_found"
    elif found.get("by"):
        errors["consumer_id"] = "owned_by_control"
    elif appliance in pairs or consumer in pairs.values():
        errors["consumer_id"] = "merged"
    elif manager is None or (twin := manager.doubles().get(appliance)) is None or twin.id != consumer:
        errors["consumer_id"] = "not_duplicate"
    if errors or sub is None:
        connection.send_result(msg["id"], {"ok": False, "errors": errors})
        return
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, CONF_APPLIANCE_MERGED: consumer})
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True, "id": appliance, "reload": True})


@websocket_command(
    {vol.Required("type"): "zephyr/consumers/remove", vol.Required("consumer_id"): str, vol.Optional("force", default=False): bool}
)
@require_admin
@callback
def ws_consumers_remove(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Remove a consumer (``consumer_id``: ``id`` is the message number). One of ZEPHYR Control:
    error ``owned_by_control``, unless ``force`` while Control is not loaded (``control_gone``)."""
    from .const import SUBENTRY_APPLIANCE
    from .ws_settings import apply_aircos

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    from .consumer_store import ROLE_CONSUMER, migrated, role
    from .control_loads import control_loaded

    ident = msg["consumer_id"]
    subentry = entry.subentries.get(ident)
    if subentry is not None and role(subentry) is not None and (migrated(entry) or subentry.subentry_type == SUBENTRY_APPLIANCE):
        if role(subentry) == ROLE_CONSUMER and subentry.data.get("by") and not (msg["force"] and not control_loaded(hass)):
            connection.send_error(msg["id"], "owned_by_control", "Registered by ZEPHYR Control: remove it there")
            return
        partner = merged_pairs(entry).get(ident)
        hass.config_entries.async_remove_subentry(entry, ident)
        if partner is not None and partner in entry.subentries:
            hass.config_entries.async_remove_subentry(entry, partner)  # merged: the one consumer goes as a whole
        hass.config_entries.async_schedule_reload(entry.entry_id)
        connection.send_result(msg["id"], {"ok": True})
        return
    aircos = _stored_aircos(entry)
    found = next((a for a in aircos if a.get("id") == ident), None)
    if found is None:
        connection.send_error(msg["id"], "not_found", f"Unknown consumer {ident}")
        return
    if found.get("by") and not (msg["force"] and not control_loaded(hass)):
        connection.send_error(msg["id"], "owned_by_control", "Registered by ZEPHYR Control: remove it there")
        return
    result = apply_aircos(hass, entry, [a for a in aircos if a.get("id") != ident], {}, check=set())
    if not result["ok"]:
        connection.send_result(msg["id"], {"ok": False, "errors": result["errors"]})
        return
    connection.send_result(msg["id"], {"ok": True})
