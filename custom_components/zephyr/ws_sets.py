"""Websocket: the sets (view, update, off-grid, peaks, battery days).

Split off from websocket_api.py without a change in behaviour (audit §4).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import async_response, require_admin, websocket_command
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CAPACITY_OVERRIDE,
    CONF_PREFERRED_SET,
    CONF_SET_AC_PV_INVERTER,
    CONF_SET_CYCLES_BEFORE,
    CONF_SET_GROUP,
    CONF_SET_MAX_CHARGE,
    CONF_SET_MAX_DELIVER,
    CONF_SET_MAX_SOC,
    CONF_SET_MIN_SOC,
    CONF_SET_NAME,
    CONF_SET_PHASE,
    CONF_SET_USE,
    DOMAIN,
    PHASES,
    SET_NAME_MAX,
)
from .core.device_table import pack_info
from .core.energy_counters import outside_bands
from .core.engine import bypass_kind
from .core.packs import PackHistory, cell_delta_mv, cell_status, judged
from .core.plan_view import past_action

if TYPE_CHECKING:
    from . import ZephyrConfigEntry
from .ws_common import _entry, _iso


def _auto_capacity(report: Any) -> float | None:
    """The capacity from the table (no override); None when a pack is not recognised."""
    from .core.device_table import set_capacity

    if report is None:
        return None
    result = set_capacity(report)
    return round(result.capacity_kwh, 2) if result.complete else None


def _activity(entry: ZephyrConfigEntry) -> list[dict[str, Any]]:
    """What the battery did in the last 24 hours, from the cost log, as segments (start, end, action)."""
    costs = entry.runtime_data.costs
    if costs is None:
        return []
    since = dt_util.utcnow() - timedelta(hours=24)
    segments: list[dict[str, Any]] = []
    for start, record in sorted(costs.records_since(since).items()):
        action = past_action(record)
        end = start + timedelta(minutes=15)
        last = segments[-1] if segments else None
        if last is not None and last["action"] == action and last["end"] == end - timedelta(minutes=15):
            last["end"] = end
        else:
            segments.append({"action": action, "start": start, "end": end})
    return [{**s, "start": _iso(s["start"]), "end": _iso(s["end"])} for s in segments]


DIST_FIELDS = ("starts_1h", "failed_starts", "blocked_s", "learned_start_s")


"""The distributor's figures per set that the panel gets (M7c §11)."""


def _set_cycles_value(coordinator: Any, runtime: Any, entry: ZephyrConfigEntry) -> float | None:
    """Cycles of a set as the sensor shows them (OPDRACHT-sensoren-pack-cycli §2)."""
    from .sensor import _cycles_of

    if getattr(runtime, "energy", None) is None:
        return None
    cycles = _cycles_of(coordinator, runtime, runtime.energy, entry)
    return None if cycles is None or cycles.value is None else round(cycles.value, 1)


def sets_view(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any]:
    """Sets with their packs, cell balance and history (SPEC-ui §3.3).

    With serial number and IP of each set, so the user can tell them apart (1-12): this is
    the local panel. They stay out of the diagnostics, logs and repo (B18)."""
    runtime = entry.runtime_data
    control = runtime.control
    assert control is not None
    now_m = time.monotonic()
    counters = control.engine.counters(now_m)
    dist = control.engine.distributor.diagnostics(now_m) if len(runtime.coordinators) > 1 else None
    targets = control.result.targets if control.result is not None else {}
    history = runtime.packs.history if runtime.packs is not None else PackHistory()
    today = dt_util.now().date()
    sets: list[dict[str, Any]] = []
    for key, coordinator in sorted(runtime.coordinators.items(), key=lambda kv: kv[1].number):
        data = coordinator.data
        report = data.report if data is not None else None
        capacity = data.capacity.capacity_kwh if data is not None and data.capacity is not None else None
        packs: list[dict[str, Any]] = []
        names: dict[str, int] = {}
        for index, pack in enumerate(report.packs if report is not None else ()):
            info = pack_info(report.product, pack.pack_type, pack.serial) if report is not None else None
            model = info.name if info is not None else None
            names[model or "?"] = names.get(model or "?", 0) + 1
            delta = cell_delta_mv(pack.cell_voltage_min, pack.cell_voltage_max)
            is_judged = judged(pack.soc, pack.cell_voltage_max, pack.power, info.capacity_kwh if info else None)
            packs.append(
                {
                    "index": index,
                    "model": model,
                    "built_in": bool(model and model.startswith("Built-in")),
                    "number": names[model or "?"],
                    "capacity_kwh": None if info is None else info.capacity_kwh,
                    "soc": pack.soc,
                    "energy_kwh": None if info is None else round(info.capacity_kwh * pack.soc / 100, 2),
                    "power_w": round(pack.power),
                    # packData.state: 0 = rest, 1 = charging, 2 = delivering (6-12: one pack rested while the set delivered).
                    "state": None if pack.state is None else int(pack.state),
                    "temp": pack.max_temperature,
                    "cell_min_v": pack.cell_voltage_min,
                    "cell_max_v": pack.cell_voltage_max,
                    "cell_delta_mv": delta,
                    "cell_judged": is_judged,
                    "cell_status": cell_status(delta, is_judged),
                    "history": history.last_days(pack.serial, today),
                }
            )
        own_counts = counters.get(key, {})
        sets.append(
            {
                "id": key,
                "number": coordinator.number,
                "name": coordinator.name_own,
                "phase": coordinator.phase,
                # OPDRACHT-verdeler-opties §1: Set gebruiken, own maximum, own minimum SOC, capacity override.
                **coordinator.own.view(),
                "capacity_override_kwh": coordinator.capacity_override,
                # §2: whether ZEPHYR counts an inverter on the PV-IN AC port (Mix; None for other sets).
                "ac_pv_inverter_found": control.ac_pv_inverter(key) if control is not None else None,
                # OPDRACHT-model-solarflow-mix §3: what ZEPHYR recognises by itself, so the panel can say
                # "Automatisch: 8,0 kWh" and suggest clearing an override that is the same.
                "capacity_auto_kwh": _auto_capacity(report),
                # §5: a suggestion from the set's jumps; the user confirms it (never filled in).
                "phase_suggestion": control.phase_suggest.suggestion(key) if control is not None else None,
                "cycles_before": entry.subentries[coordinator.subentry_id].data.get(CONF_SET_CYCLES_BEFORE)
                if coordinator.subentry_id in entry.subentries
                else None,
                # The running count of the sensor, for the dashboard card (sets card).
                "cycles": _set_cycles_value(coordinator, runtime, entry),
                "host": coordinator.host,
                "serial": coordinator.serial,
                "model": coordinator.model_name,
                "online": bool(data is not None and data.online),
                "status": None if data is None else str(data.status),
                # OPDRACHT-na-herstart-ha-bevroren-rapport §1: the set reports a power it cannot give
                # (frozen); its power is then taken from the packs. Panel: "no current values".
                "stale_power": bool(report is not None and report.stale_power),
                # §3.4: what a set in bypass does (``solar``, ``offgrid``, ``other``), else None.
                "bypass_kind": bypass_kind(report) if report is not None and report.bypass else None,
                "soc": None if report is None else report.soc,
                "capacity_kwh": capacity,
                "energy_kwh": None if report is None or capacity is None else round(capacity * report.soc / 100, 2),
                "power_w": None if report is None else round(report.battery_power_ac),
                "solar_w": None if report is None else round(report.solar_power),
                # mix-4000 §5: the packs alone (``power_w`` is the AC exchange, own solar included).
                "pack_w": None if report is None else round(report.pack_power_ac),
                # OPDRACHT-mix-pv-in-ac-poort (a, c): a Mix with an inverter on its PV-IN AC port.
                # ``power_w`` holds that solar passing through; ``pack_w`` is the packs alone.
                "ac_pv": None if report is None or report.ac_pv_switch is None else _ac_pv_view(report),
                "enclosure_temp": None if report is None else report.enclosure_temperature,
                "limits": None if report is None else {"min": report.min_soc, "max": report.max_soc},
                # OPDRACHT-soc-grenzen-per-set §6: what ZEPHYR keeps for this set, and §3/§4: what it
                # writes to the set (the same, unless an own limit is beyond the firmware's range).
                **_own_limits(runtime, coordinator),
                # OPDRACHT-setgrenzen-melding §2-3: maximum power as reported next to the model's.
                "power_limits": coordinator.power_limits(),
                "limit_changed_at": coordinator.limit_changed_at,
                "limit_previous": coordinator.limit_previous,
                "last_full": None if report is None else history.sets_full.get(report.serial),
                # OPDRACHT-ui-relais-kolommen: what the set did (acStatus, else packState), and what ZEPHYR asked.
                "relays_24h": own_counts.get("set_switches_24h"),
                # OPDRACHT-schakelingen-op-vermogen: went charging or delivering today, by power.
                "switches_today": own_counts.get("power_switches_today"),
                "switches_today_by_dir": own_counts.get("power_switches_by_dir_today"),
                "switches_today_commanded": own_counts.get("power_switches_commanded_today"),
                "relays_commanded_24h": own_counts.get("relay_commanded_24h"),
                "packs": packs,
                # OPDRACHT-ac-meter-per-set: the own AC meter of the set and the line under each field.
                "meter": runtime.set_meters.view(key) if runtime.set_meters is not None else None,
                # §B: the result of *Rendement uit historie* and what the planner uses now.
                "planner_efficiency": _planner_efficiency(runtime, key),
                # OPDRACHT-offgrid-paneel-data: the off-grid socket (None without one).
                "offgrid": entry.runtime_data.control.offgrid_view(key) if entry.runtime_data.control is not None else None,
                # M7c §11: with more than one set, what the distributor does with this set.
                "distributor": None
                if dist is None
                else {
                    "setpoint": targets.get(key),
                    "active": key in dist["active"],
                    **{k: v for k, v in dist["sets"].get(key, {}).items() if k in DIST_FIELDS},
                },
                # OPDRACHT-melding-alleen-lezen-elke-herstart: also in the Zendure integration, which only reads.
                "read_only_elsewhere": runtime.elsewhere is not None and bool(runtime.elsewhere.readers(coordinator.number)),
                # OPDRACHT-andere-integratie-alleen-lezen: per integration, for the button.
                "elsewhere": _elsewhere_view(runtime, coordinator),
                # OPDRACHT-tekort-paneel-data: the set does less than its limit (heat); as in the diagnosis.
                "shortfall": entry.runtime_data.control.shortfall_view(key) if entry.runtime_data.control is not None else None,
                # OPDRACHT-laadmaximum-per-set-leren: "Laadt tot ±550 W (geleerd; grens 1000 W)".
                "charge_ceiling": entry.runtime_data.control.charge_ceiling_view(key) if entry.runtime_data.control is not None else None,
                # OPDRACHT-verdeler-voorkeursset: the set that works first.
                "preferred": len(runtime.coordinators) > 1 and control.engine.settings.preferred_set == coordinator.number,
                # The set calibrates by itself (socStatus 1): since when, and until when delivering waits at most.
                "calibration": entry.runtime_data.control.set_calibration_watch.view(key)
                if entry.runtime_data.control is not None
                else None,
                # OPDRACHT-kalibratie-duur-vastleggen §5: how often and how long it calibrated before.
                "calibration_stats": entry.runtime_data.control.set_calibration_watch.stats(key)
                if entry.runtime_data.control is not None
                else None,
            }
        )
    rank = dist.get("rank") if dist is not None else None
    return {
        "now": dt_util.utcnow().isoformat(),
        "sets": sets,
        "activity_24h": _activity(entry),
        # OPDRACHT-verdeler-voorkeursset: the order per direction (set numbers), with more than one set.
        "distributor_rank": rank if rank and (rank["deliver"] or rank["charge"]) else None,
        # What the sets can do together, as the planner uses it: each set within its own maximum,
        # the general maximum and the circuits (W).
        "together": _together(control),
    }


def _together(control: Any) -> dict[str, int] | None:
    if control is None:
        return None
    charge, deliver = control.power_limits_kw()
    return {"charge_w": round(charge * 1000), "deliver_w": round(deliver * 1000)}


def _planner_efficiency(runtime: Any, key: str) -> dict[str, Any] | None:
    """§B: the efficiency the planner uses now, and whether it comes from this set's meter history."""
    planner = runtime.planner
    battery = planner.outcome.battery if planner is not None and planner.outcome is not None else None
    if battery is None:
        return None
    source = runtime.set_meters.source_of(key) if runtime.set_meters is not None else "set"
    view: dict[str, Any] = {
        "eta_in": battery.eta_in,
        "eta_out": battery.eta_out,
        "source": source,
        "drain_w": round(battery.drain_kw * 1000, 1),
    }
    # OPDRACHT-planner-rendement-celverlies §2.4: the factors from what the SOC does, and the days.
    soc = runtime.costs.soc_efficiency if runtime.costs is not None else {}
    view |= {
        "soc_correction_in": soc.get("in", 1.0),
        "soc_correction_out": soc.get("out", 1.0),
        "days": min(int(soc.get("days_in") or 0), int(soc.get("days_out") or 0)),
        "soc_days_in": int(soc.get("days_in") or 0),
        "soc_days_out": int(soc.get("days_out") or 0),
    }
    # The counters are kept per serial, not per subentry (``outside_bands_kwh`` was never found before).
    coordinator = runtime.coordinators.get(key)
    serial = coordinator.serial if coordinator is not None else key
    counter = runtime.energy.counters.sets.get(serial) if runtime.energy is not None else None
    if counter is not None:
        view["outside_bands_kwh"] = outside_bands(counter)
    # OPDRACHT-ui-planner-rekent-met-over-0-dagen: the days the bands (and so η) were measured on (at
    # most 14); ``days`` above is the SOC correction's, not this.
    view["days_learned"] = len(counter.bands) if counter is not None else None
    # OPDRACHT-rendement-nieuwe-set §3.5: what the meter choice used and why (null without a meter).
    view["meter_basis"] = runtime.set_meters.basis_of(key) if runtime.set_meters is not None else None
    # OPDRACHT rendement 21-12: what the planner's one number rests on, for all sets together
    # (source manual / meter / set / default, the days and the kWh through all sets).
    last = runtime.set_meters.last_planner if runtime.set_meters is not None else None
    view["planner_basis"] = (last or {}).get("basis")
    if view["planner_basis"]:
        view["source"] = view["planner_basis"]["source"]
    return view


def _set_numbers(runtime: Any, options: Mapping[str, Any]) -> list[str]:
    """The sets' numbers as text for *Preferred set*, the stored one included."""
    numbers = {str(c.number) for c in runtime.coordinators.values()}
    stored = str(options.get(CONF_PREFERRED_SET) or "")
    if stored.isdigit():
        numbers.add(stored)
    return sorted(numbers, key=int)


@websocket_command({vol.Required("type"): "zephyr/sets"})
@callback
def ws_sets(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Sets and their batteries for the screen Accu/Sets (SPEC-ui §4.3)."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], sets_view(hass, entry))


@websocket_command(
    {
        vol.Required("type"): "zephyr/sets/offgrid",
        vol.Required("set_id"): str,  # not "id": that is the message number of the websocket
        vol.Required("mode"): vol.In(["on", "off"]),
    }
)
@require_admin
@async_response
async def ws_sets_offgrid(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The off-grid socket of a set on or off (OPDRACHT-offgrid-paneel-data §2): writes only
    ``gridOffMode``, then checks it; the panel refreshes zephyr/sets."""
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    why = await control.async_set_offgrid(msg["set_id"], msg["mode"])
    if why is not None:
        connection.send_error(msg["id"], why, OFFGRID_WHY.get(why, why), **_translated(f"offgrid_{why}"))
        return
    connection.send_result(msg["id"], {})


@websocket_command(
    {
        vol.Required("type"): "zephyr/sets/charge_max",
        vol.Required("set_id"): str,
        # None (or left out): the model's maximum.
        vol.Optional("w"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=0, max=10_000))),
    }
)
@require_admin
@async_response
async def ws_sets_charge_max(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The set's own charge limit (``chargeMaxLimit``) on the user's request: a set that came from
    HEMS or another controller keeps its old limit otherwise, and ZEPHYR never charges above it."""
    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    why = await control.async_set_charge_max(msg["set_id"], msg.get("w"))
    if why is not None:
        connection.send_error(msg["id"], why, CHARGE_MAX_WHY.get(why, why), **_translated(f"charge_max_{why}"))
        return
    connection.send_result(msg["id"], {})


CHARGE_MAX_WHY: Final = {
    "shadow": "ZEPHYR writes nothing in shadow mode",
    "not_supported": "The set is offline or its model's maximum is not known",
    "too_high": "Above the model's maximum",
    "flash_limit": "The set's flash limit is reached; the limit is not written",
    "not_sent": "The set did not take the command",
}


OFFGRID_WHY: Final = {
    "shadow": "ZEPHYR writes nothing in shadow mode",
    "not_supported": "This set has no off-grid socket",
    "flash_limit": "The set's flash limit is reached; the socket is not switched",
    "not_sent": "The set did not take the command",
}


def _translated(key: str, **placeholders: str) -> dict[str, Any]:
    """REVIEW-audit-consistentie A3: a code and placeholders the panel can show in the user's
    language (the English message stays for an older panel)."""
    return {"translation_domain": DOMAIN, "translation_key": key, "translation_placeholders": placeholders}


@websocket_command(
    {
        vol.Required("type"): "zephyr/sets/update",
        vol.Required("sets"): [
            {
                vol.Required("id"): str,
                vol.Optional("name"): vol.Any(None, vol.All(str, vol.Length(max=SET_NAME_MAX))),
                vol.Optional("phase"): vol.Any(None, "", vol.In(PHASES)),
                vol.Optional("cycles_before"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100_000))),
                # OPDRACHT-verdeler-opties §1: per set, live (no reload).
                vol.Optional("use"): bool,
                vol.Optional("max_charge"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=0, max=10_000))),
                vol.Optional("max_deliver"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=0, max=10_000))),
                vol.Optional("min_soc"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=5, max=90))),
                # OPDRACHT-soc-grenzen-per-set §2: own maximum, below the general one.
                vol.Optional("max_soc"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=50, max=100))),
                # OPDRACHT-groepszekering-per-fase §2: the circuit of the set (empty: by its phase).
                vol.Optional("group"): vol.Any(None, "", vol.In(["A", "B", "C", "D"])),
                # OPDRACHT-mix-4000-vermogen-en-meldingen §2: an inverter on the PV-IN AC port (Mix).
                vol.Optional("ac_pv_inverter"): vol.In(["auto", "yes", "no"]),
                vol.Optional("capacity_kwh"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100))),
                # OPDRACHT-ac-meter-per-set §A: the own AC meter (None: no meter).
                vol.Optional("meter"): vol.Any(
                    None,
                    vol.Schema(
                        {
                            vol.Optional("power_mode", default="none"): vol.In(["none", "signed", "split"]),
                            vol.Optional("power_entity"): vol.Any(None, cv.entity_id),
                            vol.Optional("power_in_entity"): vol.Any(None, cv.entity_id),
                            vol.Optional("power_out_entity"): vol.Any(None, cv.entity_id),
                            vol.Optional("invert", default=False): bool,
                            vol.Optional("energy_in_entity"): vol.Any(None, cv.entity_id),
                            vol.Optional("energy_out_entity"): vol.Any(None, cv.entity_id),
                            # No longer used (the history read once is gone); still accepted from a
                            # panel the browser kept in its cache.
                            vol.Optional("soc_entity"): vol.Any(None, cv.entity_id),
                        }
                    ),
                ),
            }
        ],
    }
)
@require_admin
@callback
def ws_sets_update(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Own name and phase per set (OPDRACHT-sets-naam-fase §1–2). Shown only: no reload."""
    from .config_flow import set_title
    from .coordinator import SetOwn
    from .core.set_meter import MeterConfig
    from .set_meter import CONF_SET_METER

    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    by_id = entry.runtime_data.coordinators
    control = entry.runtime_data.control
    general_min = control.engine.settings.min_soc if control is not None else 0.0
    general_max = control.engine.settings.max_soc if control is not None else 100.0
    for item in msg["sets"]:
        if item["id"] not in by_id:
            connection.send_error(msg["id"], "not_found", f"Unknown set {item['id']}")
            return
        if item.get("min_soc") is not None and item["min_soc"] <= general_min:
            # B24: only higher than the general minimum (which is what the device itself keeps).
            connection.send_error(
                msg["id"],
                "invalid_format",
                f"min_soc must be above the general {general_min:g} %",
                **_translated("set_min_above_general", set=item["id"], general=f"{general_min:g}"),
            )
            return
        if item.get("max_soc") is not None:
            own_min = item["min_soc"] if "min_soc" in item else by_id[item["id"]].own.min_soc
            bottom = max(general_min, own_min or 0.0)
            if item["max_soc"] >= general_max or item["max_soc"] < bottom + 10:
                # §2: only below the general maximum, and at least 10 % above the minimum.
                connection.send_error(
                    msg["id"],
                    "invalid_format",
                    f"max_soc must be below the general {general_max:g} % and at least {bottom + 10:g} %",
                    **_translated("set_max_range", set=item["id"], general=f"{general_max:g}", bottom=f"{bottom + 10:g}"),
                )
                return
    asked = {item["id"]: item["use"] for item in msg["sets"] if "use" in item}
    if not any(asked.get(key, c.own.use) for key, c in by_id.items()):
        connection.send_error(msg["id"], "invalid_format", "At least one set stays in use", **_translated("set_one_in_use"))
        return
    changed = 0
    for item in msg["sets"]:
        coordinator = by_id[item["id"]]
        subentry = entry.subentries[coordinator.subentry_id]
        data = dict(subentry.data)
        for key, conf in (("name", CONF_SET_NAME), ("phase", CONF_SET_PHASE), ("group", CONF_SET_GROUP)):
            if key not in item:
                continue
            value = item[key].strip() if isinstance(item[key], str) else item[key]
            if value:
                data[conf] = value
            else:
                data.pop(conf, None)
        for key, conf in (
            ("max_charge", CONF_SET_MAX_CHARGE),
            ("max_deliver", CONF_SET_MAX_DELIVER),
            ("min_soc", CONF_SET_MIN_SOC),
            ("max_soc", CONF_SET_MAX_SOC),
        ):
            if key in item:
                if item[key]:
                    data[conf] = item[key]
                else:
                    data.pop(conf, None)
        if "ac_pv_inverter" in item:
            if item["ac_pv_inverter"] == "auto":
                data.pop(CONF_SET_AC_PV_INVERTER, None)
            else:
                data[CONF_SET_AC_PV_INVERTER] = item["ac_pv_inverter"]
        if "use" in item:
            if item["use"]:
                data.pop(CONF_SET_USE, None)  # on is the default
            else:
                data[CONF_SET_USE] = False
        if "capacity_kwh" in item:
            if item["capacity_kwh"]:
                data[CONF_CAPACITY_OVERRIDE] = round(float(item["capacity_kwh"]), 2)
            else:
                data.pop(CONF_CAPACITY_OVERRIDE, None)
        if "cycles_before" in item:  # OPDRACHT-sensoren-pack-cycli §2: added to the own count
            if item["cycles_before"]:
                data[CONF_SET_CYCLES_BEFORE] = round(float(item["cycles_before"]), 1)
            else:
                data.pop(CONF_SET_CYCLES_BEFORE, None)
        if "meter" in item:
            meter = MeterConfig.from_data(item["meter"])
            if meter is None:
                data.pop(CONF_SET_METER, None)
            else:
                data[CONF_SET_METER] = meter.as_data()
            if entry.runtime_data.set_meters is not None:
                entry.runtime_data.set_meters.load(item["id"], data.get(CONF_SET_METER))
        name = data.get(CONF_SET_NAME) or None
        title = set_title(coordinator.number, coordinator.model_name, name)
        if data == dict(subentry.data) and title == subentry.title:
            continue
        entry.runtime_data.quiet_updates += 1
        if not hass.config_entries.async_update_subentry(entry, subentry, data=data, title=title):
            entry.runtime_data.quiet_updates -= 1
        coordinator.name_own = name
        coordinator.phase = data.get(CONF_SET_PHASE) or None
        coordinator.own = SetOwn.from_data(data)
        override = data.get(CONF_CAPACITY_OVERRIDE)
        coordinator.capacity_override = float(override) if override else None
        changed += 1
    connection.send_result(msg["id"], {"changed": changed, "reload": False})


@websocket_command({vol.Required("type"): "zephyr/peak"})
@callback
def ws_peak(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """OPDRACHT-capaciteitstarief §6/§10: the card *Kwartierpiek*: the running quarter, the month,
    what shaving saved, the last quarter that went over, the tariff and the reserve."""
    from .core.peak import panel_view

    entry = _entry(hass)
    control = entry.runtime_data.control if entry is not None else None
    if entry is None or control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    totals = entry.runtime_data.totals()
    settings = control.engine.settings
    usable = entry.runtime_data.usable_kwh(settings.min_soc, settings.max_soc)  # audit 3.7
    reserve, source = control.peak_reserve_kwh(usable, max(totals.sets_online, 1))
    view = panel_view(control.engine.peak_view(time.time()), control.peak_tariff())
    connection.send_result(
        msg["id"],
        {**view, "possible": control.peak_possible, "reserve": {"kwh": round(reserve, 2), "source": source}},
    )


@websocket_command({vol.Required("type"): "zephyr/battery_days"})
@async_response
async def ws_battery_days(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """What the battery did per day, the last 7 days, from the cost log (SPEC-ui §4.3)."""
    from .core.battery_days import battery_days

    entry = _entry(hass)
    costs = entry.runtime_data.costs if entry is not None else None
    control = entry.runtime_data.control if entry is not None else None
    if entry is None or costs is None or control is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    runtime = entry.runtime_data
    settings = control.engine.settings
    today = dt_util.now().date()
    records = await costs.async_records(today - timedelta(days=6), today)
    capacity = runtime.totals().capacity_kwh
    usable = runtime.usable_kwh(settings.min_soc, settings.max_soc) if capacity else None  # audit 3.7
    tz = dt_util.get_default_time_zone()
    result = battery_days(records, today, tz, usable, capacity or None)
    # OPDRACHT-ac-meter-per-set §C: the efficiency from the sets' own meters next to it.
    meters = runtime.set_meters
    if meters is not None:
        start = dt_util.as_utc(dt_util.start_of_local_day(today - timedelta(days=6)))
        week = await meters.async_week(start, dt_util.utcnow())
        result["week"]["efficiency_meter"] = week["together"]
        result["week"]["efficiency_meter_days"] = week["together_days"]
        result["week"]["meter_sets"] = week["meter_sets"]
        # The sets' own figure together, weighted by what went in, over the sets with enough days
        # (a set whose power sensor has gaps counts only a few days and is left out): the same
        # measure as *(set)* per set. ``efficiency`` stays the battery's figure from the cost log.
        full = [
            s
            for s in week["sets"].values()
            if s.get("efficiency") is not None and (s.get("efficiency_days") or 0) >= SET_DAYS_ENOUGH and (s.get("set_in_kwh") or 0) > 0
        ]
        weight = sum(s["set_in_kwh"] for s in full)
        result["week"]["efficiency_sets"] = round(sum(s["efficiency"] * s["set_in_kwh"] for s in full) / weight, 3) if weight else None
        result["week"]["efficiency_sets_n"] = len(full)
        if len(week["sets"]) > 1 or week["meter_sets"]:
            result["sets"] = [
                {
                    k: s[k]
                    for k in (
                        "id",
                        "number",
                        "name",
                        "efficiency",
                        "efficiency_days",
                        "efficiency_meter",
                        "efficiency_meter_days",
                        "standby_w",
                        "power_sensor",
                        "power_entity",
                        "power_hours",
                        "meter",
                    )
                }
                for s in week["sets"].values()
            ]
    connection.send_result(msg["id"], result)


SET_DAYS_ENOUGH = 5
"""Days of the week a set's own figure needs before it counts (and is shown without a note)."""


@websocket_command({vol.Required("type"): "zephyr/elsewhere"})
@callback
def ws_elsewhere(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """OPDRACHT-ui-integratie-leest-alleen §4: per other integration ZEPHYR's sets in it."""
    entry = _entry(hass)
    runtime = entry.runtime_data if entry is not None else None
    if runtime is None or runtime.elsewhere is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], runtime.elsewhere.view())


@websocket_command(
    {
        vol.Required("type"): "zephyr/elsewhere/ack",
        vol.Required("integration"): str,
        vol.Required("read_only"): bool,
    }
)
@require_admin
@callback
def ws_elsewhere_ack(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """§3.1: *Deze integratie leest alleen* (or withdraw), per integration for all its sets."""
    entry = _entry(hass)
    runtime = entry.runtime_data if entry is not None else None
    if runtime is None or runtime.elsewhere is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    if not runtime.elsewhere.ack(msg["integration"], msg["read_only"]):
        connection.send_error(msg["id"], "not_found", "ZEPHYR has no set in this integration")
        return
    connection.send_result(msg["id"], runtime.elsewhere.view())


def _elsewhere_view(runtime: Any, coordinator: Any) -> list[dict[str, Any]]:
    """The other integrations this set is in, and whether each only reads (confirmed or found)."""
    if runtime.elsewhere is None:
        return []
    return [
        {"integration": f["integration"], "read_only": bool(f.get("read_only")), "acked": bool(f.get("acked"))}
        for f in runtime.elsewhere.found
        if f["set"] == coordinator.number
    ]


def _ac_pv_view(report: Any) -> dict[str, Any]:
    """OPDRACHT-mix-pv-in-ac-poort (c): the PV-IN AC port of a SolarFlow Mix."""
    return {
        "port": "open" if report.ac_pv_switch else "closed",
        "power_w": None if report.ac_pv_power is None else round(report.ac_pv_power),
        "pack_w": round(report.pack_power_ac),
        "coupling_state": report.ac_coupling_state,
    }


def _own_limits(runtime: Any, coordinator: Any) -> dict[str, Any]:
    """``effective_limits`` (what ZEPHYR keeps) and ``written_limits`` (what goes to the set)."""
    from .core.engine import firmware_soc_limits, own_soc_limits

    control = runtime.control
    if control is None:
        return {"effective_limits": None, "written_limits": None, "own_min_soc": None, "own_max_soc": None}
    settings = control.engine.settings
    floor, ceil = own_soc_limits(settings.min_soc, settings.max_soc, coordinator.own.min_soc, coordinator.own.max_soc)
    low, high = firmware_soc_limits(floor, ceil)
    return {
        "own_min_soc": coordinator.own.min_soc,
        "own_max_soc": coordinator.own.max_soc,
        "effective_limits": {"min": floor, "max": ceil},
        "written_limits": {"min": low, "max": high},
    }
