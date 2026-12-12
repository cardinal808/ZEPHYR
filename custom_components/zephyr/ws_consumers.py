"""Websocket: one list of consumers (OPDRACHT-ui-verbruikers-een-lijst, step 1).

The panel sees appliances (config subentries, learned per run) and large consumers (the list
in the options, learned per hour) as one list with a kind and four choices: plan, from the
battery, forecast and grid. Until the storage is merged (step 3) each consumer lives in one of
the two stores; a change of ``plan_mode`` between ``run`` and the others moves it to the other
store (a new id; what was learned starts over, as the panel says).
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import require_admin, websocket_command
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant, callback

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
FLOORS: Final = ("attic", "first", "ground", "shed", "outside")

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
    from .ws_settings import _aircos_view, _weather_view

    weather = _weather_view(hass, entry)["used"]
    house = entry.runtime_data.house
    manager = entry.runtime_data.appliances
    temperature = entry.runtime_data.temperature_use
    out: list[dict[str, Any]] = []
    if manager is not None:
        washers = [a.id for a in manager.appliances.values() if a.kind == "washer"]
        for a in manager.appliances.values():
            floor = house.floor_of(a.id, a.kind) if house is not None else None
            entities: dict[str, Any] = {
                "power": a.power_entity,
                "energy": None,
                "extra_energy": [],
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
                    "sets_breaker": None,
                    "floor": floor,
                    "outside": floor == "outside",
                    **a.when(),
                    "after_washer": after if a.after_washer else None,
                    "learned": {"runs": a.counted_runs, "days": 0},
                    "learned_power_w": None,
                    "learned_kwh_day": None,
                    "max_power_w": None,
                    "by": None,
                    "needs": _needs(entities, weather),
                }
            )
    for item in _aircos_view(hass, entry):
        learned = (temperature.learned.get(item["id"]) or {}) if temperature is not None else {}
        entities = {
            "power": item.get("power_entity"),
            "energy": item.get("energy_entity"),
            "extra_energy": [e for e in item.get("energy_entities") or [] if e != item.get("energy_entity")],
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
                "sets_breaker": item.get("sets_breaker"),
                "floor": item.get("floor"),
                "outside": item.get("floor") == "outside",
                "heating_limit_c": item.get("heating_limit_c"),
                "cooling_limit_c": item.get("cooling_limit_c"),
                "can_cool": item.get("can_cool"),
                "outdoor_entity": item.get("outdoor_entity"),
                "time_mode": None,
                "time": None,
                "after_washer": None,
                "learned": {"runs": 0, "days": len(learned.get("days") or {})},
                "learned_power_w": boilers.learned_power_w(item["id"]) if boilers is not None else None,
                "learned_kwh_day": boilers.learned_kwh_day(item["id"]) if boilers is not None else None,
                "power_w": item.get("power_w"),
                "kwh_per_day": item.get("kwh_per_day"),
                "ready_at": list(item.get("ready_at") or []),
                "interruptible": item.get("interruptible", True),
                "switch_by_zephyr": bool(item.get("switch_by_zephyr")),
                "max_power_w": item.get("max_power_w"),
                "by": item.get("by"),
                "also_appliance": item.get("also_appliance"),
                "meter_warning": item.get("meter_warning"),
                "needs": _needs(entities, weather),
            }
        )
    return {"consumers": out, "kinds": DEFAULTS, "weather_entity": weather}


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
        vol.Optional("voltage"): vol.Any(None, str),
        vol.Optional("climate"): vol.Any(None, str),
        vol.Optional("switch"): vol.Any(None, str),
    },
    vol.Optional("plan_mode"): vol.In(PLAN_MODES),
    vol.Optional("not_from_battery"): bool,
    vol.Optional("excluded_modes"): [str],
    vol.Optional("forecast"): vol.In(FORECASTS),
    vol.Optional("sets_breaker"): vol.Any(None, vol.In(["L1", "L2", "L3", "all"])),
    vol.Optional("floor"): vol.Any(None, vol.In(FLOORS)),
    vol.Optional("heating_limit_c"): vol.All(vol.Coerce(float), vol.Range(min=10, max=22)),
    vol.Optional("cooling_limit_c"): vol.All(vol.Coerce(float), vol.Range(min=18, max=28)),
    vol.Optional("outdoor_entity"): vol.Any(None, str),
    vol.Optional("time_mode"): vol.Any(None, vol.In(("ready", "start", "cheapest"))),
    vol.Optional("time"): vol.Any(None, "", _HHMM),
    vol.Optional("after_washer"): vol.Any(None, str),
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
    for key in (
        "not_from_battery",
        "excluded_modes",
        "sets_breaker",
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


def _appliance_data(item: dict[str, Any], before: dict[str, Any]) -> dict[str, Any]:
    """A consumer from the panel as the data of an appliance subentry (absent: as before)."""
    from .const import (
        CONF_APPLIANCE_AFTER_WASH,
        CONF_APPLIANCE_FROM,
        CONF_APPLIANCE_KIND,
        CONF_APPLIANCE_NAME,
        CONF_APPLIANCE_PARTS,
        CONF_APPLIANCE_PLANNABLE,
        CONF_APPLIANCE_POWER,
        CONF_APPLIANCE_TIME,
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
    if item["kind"] == "other":
        data[CONF_APPLIANCE_PLANNABLE] = item.get("plan_mode", "run" if data.get(CONF_APPLIANCE_PLANNABLE) else "none") == "run"
    if item.get("time_mode"):
        data[CONF_APPLIANCE_TIME_MODE] = item["time_mode"]
        time = item.get("time") or ""
        if item["time_mode"] == "cheapest" or not time:
            data.pop(CONF_APPLIANCE_TIME, None)
        else:
            data[CONF_APPLIANCE_TIME] = time if len(time) == 8 else f"{time}:00"
        # The time mode replaces the parts of the day and the window (kept until step 3 is not needed).
        for key in (CONF_APPLIANCE_PARTS, CONF_APPLIANCE_FROM, CONF_APPLIANCE_UNTIL):
            data.pop(key, None)
    if "after_washer" in item:
        if item["after_washer"]:
            data[CONF_APPLIANCE_AFTER_WASH] = item["after_washer"]
        else:
            data.pop(CONF_APPLIANCE_AFTER_WASH, None)
    return data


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
    from .const import CONF_APPLIANCE_NAME, CONF_APPLIANCE_POWER, SUBENTRY_APPLIANCE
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
    entities = item.get("entities") or {}
    errors: dict[str, str] = {}
    for key, entity in entities.items():
        for e in entity if isinstance(entity, list) else [entity]:
            if e and hass.states.get(e) is None:
                errors[f"entities.{key}"] = "not_found"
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
            }
        data = _appliance_data(item, before)
        if not data.get(CONF_APPLIANCE_POWER) and item["plan_mode"] == "run":
            connection.send_result(msg["id"], {"ok": False, "errors": {"plan_mode": "needs_meter"}})
            return
        name = str(data.get(CONF_APPLIANCE_NAME) or (sub.title if sub is not None else "")).strip()
        others = [str(s.data.get(CONF_APPLIANCE_NAME) or s.title) for k, s in appliances.items() if k != ident]
        error = name_error(name, others)
        if error is not None:
            connection.send_result(msg["id"], {"ok": False, "errors": {"name": error}})
            return
        data[CONF_APPLIANCE_NAME] = name
        if sub is not None:
            if data != dict(sub.data) or name != sub.title:
                hass.config_entries.async_update_subentry(entry, sub, data=data, title=name)
            new_id = sub.subentry_id
        elif in_aircos is not None and ident is not None and ident in entry.subentries:
            # A large consumer becomes an appliance: the same subentry, the same id (step 3).
            rest = [a for i, a in enumerate(aircos) if i != in_aircos]
            former = entry.subentries[ident]
            hass.config_entries.async_update_subentry(entry, former, data={**data, "role": ROLE_APPLIANCE}, title=name)
            result = apply_aircos(hass, entry, rest, {})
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
            before = {"name": sub.data.get(CONF_APPLIANCE_NAME) or sub.title, "power_entity": sub.data.get(CONF_APPLIANCE_POWER)}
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
        result = apply_aircos(hass, entry, aircos, msg)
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
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True, "id": new_id, "moved": moved, "reload": True})


@websocket_command({vol.Required("type"): "zephyr/consumers/remove", vol.Required("consumer_id"): str})
@require_admin
@callback
def ws_consumers_remove(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Remove a consumer (``consumer_id``: ``id`` is the message number). One of ZEPHYR Control:
    error ``owned_by_control``."""
    from .const import SUBENTRY_APPLIANCE
    from .ws_settings import apply_aircos

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    from .consumer_store import ROLE_CONSUMER, migrated, role

    ident = msg["consumer_id"]
    subentry = entry.subentries.get(ident)
    if subentry is not None and role(subentry) is not None and (migrated(entry) or subentry.subentry_type == SUBENTRY_APPLIANCE):
        if role(subentry) == ROLE_CONSUMER and subentry.data.get("by"):
            connection.send_error(msg["id"], "owned_by_control", "Registered by ZEPHYR Control: remove it there")
            return
        hass.config_entries.async_remove_subentry(entry, ident)
        hass.config_entries.async_schedule_reload(entry.entry_id)
        connection.send_result(msg["id"], {"ok": True})
        return
    aircos = _stored_aircos(entry)
    found = next((a for a in aircos if a.get("id") == ident), None)
    if found is None:
        connection.send_error(msg["id"], "not_found", f"Unknown consumer {ident}")
        return
    if found.get("by"):
        connection.send_error(msg["id"], "owned_by_control", "Registered by ZEPHYR Control: remove it there")
        return
    result = apply_aircos(hass, entry, [a for a in aircos if a.get("id") != ident], {})
    if not result["ok"]:
        connection.send_result(msg["id"], {"ok": False, "errors": result["errors"]})
        return
    connection.send_result(msg["id"], {"ok": True})
