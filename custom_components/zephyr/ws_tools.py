"""Websocket: planned appliances, own-use and small-power measurements, cost export.

Split off from websocket_api.py without a change in behaviour (audit §4).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Final

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import async_response, require_admin, websocket_command
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from . import ZephyrConfigEntry
from .const import DOMAIN
from .ws_common import _entry


def _appliances(hass: HomeAssistant, connection: ActiveConnection, msg_id: int) -> Any:
    entry = _entry(hass)
    if entry is None or entry.runtime_data.appliances is None:
        connection.send_error(msg_id, "not_loaded", "ZEPHYR is not loaded")
        return None
    return entry.runtime_data.appliances


_HHMM = vol.Match(r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$")


@websocket_command(
    {
        vol.Required("type"): "zephyr/appliances/update",
        vol.Required("appliances"): [
            {
                vol.Required("id"): str,
                vol.Optional("name"): str,
                vol.Optional("window_from"): vol.Any("", _HHMM),
                vol.Optional("window_until"): _HHMM,
                vol.Optional("parts"): [vol.In(("morning", "afternoon", "evening", "night"))],
                vol.Optional("after_washer"): bool,
            }
        ],
    }
)
@require_admin
@callback
def ws_appliances_update(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Window and 'after the washing' per appliance from the panel (Instellingen → Apparaten); one reload."""
    from .const import CONF_APPLIANCE_AFTER_WASH, CONF_APPLIANCE_FROM, CONF_APPLIANCE_PARTS, CONF_APPLIANCE_UNTIL, SUBENTRY_APPLIANCE

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    from .const import CONF_APPLIANCE_NAME
    from .core.appliances import name_error

    keys = {"window_from": CONF_APPLIANCE_FROM, "window_until": CONF_APPLIANCE_UNTIL, "after_washer": CONF_APPLIANCE_AFTER_WASH}
    appliances = {k: v for k, v in entry.subentries.items() if v.subentry_type == SUBENTRY_APPLIANCE}
    for item in msg["appliances"]:
        if item["id"] not in appliances:
            connection.send_error(msg["id"], "not_found", f"Unknown appliance {item['id']}")
            return
    # OPDRACHT-naam-apparaten-wijzigen §1: the names after this message, checked before anything changes.
    names = {k: str(v.data.get(CONF_APPLIANCE_NAME) or v.title) for k, v in appliances.items()}
    for item in msg["appliances"]:
        if "name" in item:
            names[item["id"]] = item["name"].strip()
    for item in msg["appliances"]:
        if "name" in item:
            error = name_error(names[item["id"]], [n for k, n in names.items() if k != item["id"]])
            if error is not None:
                connection.send_error(
                    msg["id"],
                    error,
                    f"Name of appliance {item['id']}: {error}",
                    translation_domain=DOMAIN,
                    translation_key=f"appliance_{error}",
                    translation_placeholders={"appliance": item["id"], "name": names[item["id"]]},
                )
                return
    changed = 0
    renamed: dict[str, str] = {}
    """Audit 2.6: appliances where only the name changed; applied live, without a reload."""
    for item in msg["appliances"]:
        subentry = appliances[item["id"]]
        data = dict(subentry.data)
        title = subentry.title
        if "name" in item:
            data[CONF_APPLIANCE_NAME] = title = names[item["id"]]
        for key, conf in keys.items():
            if key not in item:
                continue
            value = item[key]
            if isinstance(value, str) and len(value) == 5:
                value = f"{value}:00"
            if value == "":
                data.pop(conf, None)
            else:
                data[conf] = value
        if item.get("parts"):
            # Parts of the day replace the old window from–until (29-11).
            data[CONF_APPLIANCE_PARTS] = [p for p in ("morning", "afternoon", "evening", "night") if p in item["parts"]]
            data.pop(CONF_APPLIANCE_FROM, None)
            data.pop(CONF_APPLIANCE_UNTIL, None)
        if data == dict(subentry.data) and title == subentry.title:
            continue
        changed += 1
        old = {k: v for k, v in subentry.data.items() if k != CONF_APPLIANCE_NAME}
        if old == {k: v for k, v in data.items() if k != CONF_APPLIANCE_NAME}:
            renamed[item["id"]] = title
            entry.runtime_data.quiet_updates += 1
            if not hass.config_entries.async_update_subentry(entry, subentry, data=data, title=title):
                entry.runtime_data.quiet_updates -= 1
        else:
            hass.config_entries.async_update_subentry(entry, subentry, data=data, title=title)
    manager = entry.runtime_data.appliances
    live = manager is not None and all(manager.rename(ident, name) for ident, name in renamed.items())
    reload = changed > len(renamed) or not live
    if reload:
        hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"changed": changed, "reload": reload})


@websocket_command({vol.Required("type"): "zephyr/appliances/remove", vol.Required("appliance_id"): str})
@require_admin
@callback
def ws_appliances_remove(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """OPDRACHT-naam-apparaten-wijzigen §5: remove an appliance (its learned and planned runs go with it); one reload."""
    from .const import SUBENTRY_APPLIANCE

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    # ``appliance_id``: ``id`` is the message number of every websocket message.
    subentry = entry.subentries.get(msg["appliance_id"])
    if subentry is None or subentry.subentry_type != SUBENTRY_APPLIANCE:
        connection.send_error(msg["id"], "not_found", f"Unknown appliance {msg['appliance_id']}")
        return
    hass.config_entries.async_remove_subentry(entry, subentry.subentry_id)
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True})


KEEP_FIELDS: Final = (
    "temperature",
    "heating_limit_c",
    "cooling_limit_c",
    "outdoor_entity",
    "kind",
    "not_from_battery",
    "excluded_modes",
    "energy_entities",
    "extra_power",
    "sets_breaker",
    "irregular",
    "plan_mode",
    "power_w",
    "kwh_per_day",
    "ready_at",
    "interruptible",
    "switch_entity",
    "switch_by_zephyr",
)


"""Fields of a large consumer that keep their stored value when the panel does not send them."""


@websocket_command({vol.Required("type"): "zephyr/self_use"})
@callback
def ws_self_use(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The own-use measurement (standby against awake at 0 W): can it start, running, last result.
    The panel shows the card only in shadow mode (``shadow``)."""
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], control.self_use_view())


@websocket_command(
    {
        vol.Required("type"): "zephyr/self_use/start",
        vol.Optional("minutes", default=60): vol.All(vol.Coerce(int), vol.Range(min=15, max=120)),
    }
)
@require_admin
@async_response
async def ws_self_use_start(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Start the measurement; only in shadow mode with the mode Standby (``blocked`` says why not)."""
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    blocked = await control.async_self_use_start(msg["minutes"])
    connection.send_result(msg["id"], {"ok": blocked is None, "blocked": blocked, **control.self_use_view()})


@websocket_command({vol.Required("type"): "zephyr/self_use/stop"})
@require_admin
@async_response
async def ws_self_use_stop(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    await control.async_self_use_stop()
    connection.send_result(msg["id"], control.self_use_view())


@websocket_command({vol.Required("type"): "zephyr/small_power"})
@callback
def ws_small_power(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The small-power measurement (OPDRACHT-meting-klein-vermogen): why it cannot start, progress,
    the last runs with their proposal, and the passive count per set."""
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if entry is None or control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], _small_power_view(entry, control))


def _small_power_view(entry: ZephyrConfigEntry, control: Any) -> dict[str, Any]:
    passive = [
        {"set": c.number, "bands": control.small_power.passive_view(key)}
        for key, c in sorted(entry.runtime_data.coordinators.items(), key=lambda kv: kv[1].number)
    ]
    return {**control.small_power.view(), "passive": passive}


@websocket_command({vol.Required("type"): "zephyr/measure_small_power/start"})
@require_admin
@async_response
async def ws_small_power_start(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Start the measurement; only in shadow mode (``refused`` lists why not, with values)."""
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if entry is None or control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    refused = await control.small_power.async_start()
    connection.send_result(msg["id"], {"ok": not refused, "refused": refused, **_small_power_view(entry, control)})


@websocket_command({vol.Required("type"): "zephyr/measure_small_power/stop"})
@require_admin
@async_response
async def ws_small_power_stop(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if entry is None or control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    await control.small_power.async_stop()
    connection.send_result(msg["id"], _small_power_view(entry, control))


@websocket_command({vol.Required("type"): "zephyr/appliances"})
@callback
def ws_appliances(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Appliances, their profiles and the planned runs with the advised start."""
    manager = _appliances(hass, connection, msg["id"])
    if manager is not None:
        connection.send_result(msg["id"], manager.view())


@websocket_command(
    {
        vol.Required("type"): "zephyr/appliances/plan",
        vol.Required("appliance"): str,
        vol.Optional("runs", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
        vol.Optional("start_after"): cv.datetime,
        vol.Optional("done_before"): cv.datetime,
        vol.Optional("fixed_start"): cv.datetime,
    }
)
@callback
def ws_appliances_plan(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Announce runs, like the button and the action zephyr.plan_appliance."""
    manager = _appliances(hass, connection, msg["id"])
    if manager is None:
        return
    appliance = manager.by_name(msg["appliance"])
    if appliance is None:
        connection.send_error(msg["id"], "not_found", "Unknown appliance")
        return
    tz = dt_util.get_default_time_zone()

    def local(key: str) -> datetime | None:
        value: datetime | None = msg.get(key)
        return None if value is None else (value if value.tzinfo else value.replace(tzinfo=tz))

    manager.plan(
        appliance.id,
        msg["runs"],
        start_after=local("start_after"),
        done_before=local("done_before"),
        fixed_start=local("fixed_start"),
    )
    connection.send_result(msg["id"], manager.view())


@websocket_command(
    {
        vol.Required("type"): "zephyr/appliances/clear",
        vol.Optional("appliance"): str,
        vol.Optional("index"): vol.All(vol.Coerce(int), vol.Range(min=0)),
    }
)
@callback
def ws_appliances_clear(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Remove one planned run (index), all runs of an appliance, or everything."""
    manager = _appliances(hass, connection, msg["id"])
    if manager is None:
        return
    if "index" in msg:
        if not manager.remove(msg["index"]):
            connection.send_error(msg["id"], "not_found", "No planned run at that index")
            return
    elif "appliance" in msg:
        appliance = manager.by_name(msg["appliance"])
        if appliance is None:
            connection.send_error(msg["id"], "not_found", "Unknown appliance")
            return
        manager.clear(appliance.id)
    else:
        manager.clear()
    connection.send_result(msg["id"], manager.view())


@websocket_command({vol.Required("type"): "zephyr/costs/csv", vol.Optional("start"): str, vol.Optional("end"): str})
@async_response
async def ws_costs_csv(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The cost log of a period (default: this month) as CSV text, for a download in the browser.
    The service ``export_costs`` still writes the same file into config/zephyr/ (automations)."""
    from .core.costs import to_csv

    entry = _entry(hass)
    costs = entry.runtime_data.costs if entry is not None else None
    if costs is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    try:
        end = date.fromisoformat(msg["end"]) if msg.get("end") else costs.period("today")[1]
        start = date.fromisoformat(msg["start"]) if msg.get("start") else end.replace(day=1)
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "start and end are dates (YYYY-MM-DD)")
        return
    if start > end:
        connection.send_error(msg["id"], "invalid_format", "start is after end")
        return
    records = await costs.async_records(start, end)
    # In the executor: a period of months is thousands of rows (review: no long loops on the loop).
    text = await hass.async_add_executor_job(to_csv, records)
    connection.send_result(
        msg["id"],
        {"filename": f"zephyr_costs_{start.isoformat()}_{end.isoformat()}.csv", "rows": len(records), "csv": text},
    )
