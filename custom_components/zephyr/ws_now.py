"""Websocket: the Now screen and the plan (subscribe, plan).

Split off from websocket_api.py without a change in behaviour (audit §4).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import websocket_command
from homeassistant.components.websocket_api.messages import event_message
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PLAN_BUFFER,
    DOMAIN,
)
from .core.engine import mode_options
from .core.forecast_plan import ACTION_KEYS, PlanOutcome, reason

if TYPE_CHECKING:
    from . import ZephyrConfigEntry
    from .control import ZephyrControl
from .language import text_language_option
from .ws_common import THROTTLE_S, _entry, _iso, _round


def _plan(hass: HomeAssistant, outcome: PlanOutcome) -> dict[str, Any]:
    tz = dt_util.get_default_time_zone()
    data: dict[str, Any] = {
        "state": str(outcome.state),
        "action": ACTION_KEYS[outcome.action],
        "reason": {"nl": reason(outcome, "nl", tz), "en": reason(outcome, "en", tz)},
        "calculated_at": _iso(outcome.calculated_at),
        "no_prices_since": _iso(outcome.no_prices_since),
        "price_now": None,
        "next": None,
    }
    if outcome.slots:
        first = outcome.slots[0]
        data["price_now"] = {"import": round(first.buy, 4), "export": round(first.sell, 4)}
        nxt = next((b for b in outcome.blocks if b.start > first.start), None)
        if nxt is not None:
            data["next"] = {
                "action": ACTION_KEYS[nxt.action],
                "start": _iso(nxt.start),
                "end": _iso(nxt.end),
                "kwh": round(nxt.kwh, 2),
                "price": round(nxt.price, 4),
                "indicative": nxt.indicative,
            }
    return data


def _airco_quality(diag: dict[str, Any]) -> str:
    since, interval = diag["seconds_since_step"], diag["mean_step_interval_s"]
    if diag.get("power_source") in ("power", "current"):
        return "measured"  # a W or A meter gives the power now
    if not diag["has_climate"]:
        return "no_climate"
    if diag["active"] and not diag["last_step_kwh"]:
        return "starting"  # running, no counter step since the start: power of the previous run
    if since is not None and interval and since > 2 * interval:
        return "fading"  # the counter is late: the estimate drops
    return "ok"


def _excluded(control: Any) -> dict[str, Any] | None:
    """The air conditioners that may not run on the battery (B41, SPEC-ui-airco §2.1,
    OPDRACHT-meerdere-aircos §5): the total, the fields of airco 1 as before, and ``items``."""
    from .core.aircos import shared_with

    loads = control.excluded
    if loads is None:
        return None
    now = time.monotonic()
    items = []
    shared = shared_with(control.aircos)
    power_shared = control.power_shared_with()
    for airco in control.aircos:
        load = loads.loads[airco.id]
        diag = load.diagnostics(now)
        items.append(
            {
                "id": airco.id,
                "name": airco.name or None,
                # OPDRACHT-ui-verbruiker-naam-per-soort: the panel names it by kind (airco, heat pump, charge point, consumer).
                "kind": airco.kind,
                "floor": airco.floor,
                "power_w": round(load.power(now)),
                "active": bool(diag["active"]),
                # OPDRACHT-niet-uit-accu-aan-zonder-vermogen: without a climate it is always active;
                # ``running`` says whether it really uses power now (the panel shows only those).
                "running": load.running(now),
                "mode": diag["mode"],
                "action": diag["action"],
                "has_climate": diag["has_climate"],
                "power_source": diag["power_source"],
                "quality": _airco_quality(diag),
                # Shared meter: power_w is that of the whole meter; do not add these up.
                "shared_with": shared.get(airco.id, []),
                # OPDRACHT-airco-buitenunit-stroom: own counter, but the meter reports the outdoor unit.
                "power_shared_with": power_shared.get(airco.id, {}).get("with", []),
            }
        )
    first = loads.first.diagnostics(now)
    return {
        "active": loads.active(),
        "running": loads.running(now),
        "power_w": round(loads.power(now)),
        "excluded_w": round(control.engine.excluded_now),
        "mode": first["mode"],
        "action": first["action"],
        "blocked_modes": first["blocked_modes"],
        "has_climate": first["has_climate"],
        "seconds_since_step": first["seconds_since_step"],
        "mean_step_interval_s": first["mean_step_interval_s"],
        "last_step_kwh": first["last_step_kwh"],
        "quality": items[0]["quality"],
        "items": items,
    }


def _airco_suggestions(hass: HomeAssistant, entities: list[str]) -> dict[str, list[str]]:
    """Sensors for *Vermogen of stroom* on the same device as the counter or climate entity (power
    first, then current), and voltage sensors (OPDRACHT-meerdere-aircos §1b)."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    devices = {e.device_id for e in (registry.async_get(x) for x in entities if x) if e is not None and e.device_id}
    power: list[str] = []
    current: list[str] = []
    voltage: list[str] = []
    for state in hass.states.async_all("sensor"):
        kind = state.attributes.get("device_class")
        if kind == "voltage":
            voltage.append(state.entity_id)
            continue
        entry = registry.async_get(state.entity_id)
        if entry is None or entry.device_id not in devices:
            continue
        if kind == "power":
            power.append(state.entity_id)
        elif kind == "current":
            current.append(state.entity_id)
    return {"meter": sorted(power) + sorted(current), "voltage": sorted(voltage)}


def _control_entities(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, str | None]:
    """Entity ids of the mode select and the live switch: the panel controls ZEPHYR through them (SPEC-ui §3)."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    return {
        "mode": registry.async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_mode"),
        "live": registry.async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_control"),
    }


def _solar_now(control: ZephyrControl, sets_solar: float) -> dict[str, Any]:
    """Solar now: PV on the sets plus inverters the sets do not see (power sensors or the counter's estimate)."""
    external, estimated = control.external_solar()
    return {
        "solar_w": _round(sets_solar + (external or 0.0), 0),
        "solar_sets_w": _round(sets_solar, 0),
        "solar_external_w": _round(external, 0),
        # The part of the external solar on the shed (house picture); 0 when all lies on the roof.
        "solar_external_shed_w": _round(control.external_solar_shed(), 0) if external is not None and not estimated else 0,
        "solar_estimated": bool(estimated and external is not None),
    }


def _pack_w(runtime: Any) -> float | None:
    """W into (+) or out of (−) the packs of the online sets, on the AC side (None without reports)."""
    reports = [c.data.report for c in runtime.coordinators.values() if c.data is not None and c.data.online and c.data.report]
    return sum(r.pack_power_ac for r in reports) if reports else None


def now_snapshot(hass: HomeAssistant, entry: ZephyrConfigEntry) -> dict[str, Any]:
    """Everything the cards *Nu*, *Accu* and *Volgende stap* need."""
    runtime = entry.runtime_data
    control = runtime.control
    assert control is not None
    totals = runtime.totals()
    result = control.result
    settings = control.engine.settings
    modes = mode_options(runtime.planner is not None)
    outcome = runtime.planner.outcome if runtime.planner is not None else None
    return {
        "updated_at": dt_util.utcnow().isoformat(),
        # OPDRACHT-taal-instelling: the panel's language (ha = as Home Assistant).
        "ui_language": text_language_option(entry.options),
        "mode": str(control.engine.mode),
        "modes": [str(m) for m in modes],
        "previous_mode": str(control.previous_mode),
        # OPDRACHT-modus-sinds-melding-48-uur: when the mode last changed (ISO), None when unknown.
        "mode_since": control.mode_since,
        "entities": _control_entities(hass, entry),
        "live": not control.shadow,
        "blockers": control.live_blockers(),
        # Live goes on without these (sets in use that are offline while another one runs).
        "live_warnings": control.live_warnings(),
        "idle_small_24h": control.idle_small.view(time.monotonic()),
        "action": None if result is None else str(result.action),
        "reason": None if result is None else {"nl": result.reason.text("nl"), "en": result.reason.text("en")},
        "reason_code": None if result is None else str(result.reason.code),
        "setpoint_w": None if result is None else result.setpoint,
        "grid_w": None if result is None else _round(result.grid_power, 0),
        # Shadow mode: grid_w is the twin's (what the meter would show); this is the real meter.
        "grid_measured_w": None if result is None or not control.engine.twin_enabled else _round(result.measured_grid_power, 0),
        # OPDRACHT-mix-4000-vermogen-en-meldingen §5: the battery is the packs. The AC exchange of a
        # set also carries its own DC solar (and a Mix's AC solar), which ``solar_w`` already has:
        # house = grid + solar − battery would count that solar twice.
        "battery_w": _round(_pack_w(runtime), 0),
        # OPDRACHT-suggesties S1: the usable energy (as ``sensor.zephyr_energy_available``).
        "energy_available": _energy_available(runtime),
        # What the sets exchange with the house (``sensor.zephyr_power``), as before.
        "exchange_w": _round(totals.power, 0),
        **_solar_now(control, totals.solar_power),
        "soc": _round(totals.soc),
        "energy_kwh": _round(totals.energy_kwh, 2),
        "capacity_kwh": _round(totals.capacity_kwh, 2),
        # What the energy in the battery cost (the cost log's pools, per quarter), with the estimated
        # price per kWh out of the battery; null without a cost log.
        "stored_cost": runtime.stored_cost(),
        "min_soc": settings.min_soc,
        "max_soc": settings.max_soc,
        "buffer_pct": float(entry.options.get(CONF_PLAN_BUFFER, 0) or 0),
        "sets_online": totals.sets_online,
        "sets_total": totals.sets_configured,
        "price_entity": bool(control.price_entity),
        "excluded": _excluded(control),
        "plan": None if outcome is None else _plan(hass, outcome),
        "curtail": runtime.curtail.view() if runtime.curtail is not None else None,
        # OPDRACHT-groepszekering-per-fase §3: the circuits that limit the sets together (why *Samen* asks less).
        "fuse_groups": control.engine.fuse_view(),
        # Z8d: large consumers on the sets' breaker and what the sets may still charge per phase.
        "shared_breaker": control.shared_breaker_view(),
        "appliances_revision": runtime.appliances.revision if runtime.appliances is not None else None,
    }


@websocket_command({vol.Required("type"): "zephyr/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Snapshot of now, then updates (at most every 2 s) until unsubscribed or the installation unloads."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    msg_id: int = msg["id"]
    runtime = entry.runtime_data
    unsubs: list[Callable[[], None]] = []
    state: dict[str, Any] = {"last": 0.0, "timer": None, "open": True}

    @callback
    def send() -> None:
        state["timer"] = None
        if not state["open"]:
            return
        state["last"] = time.monotonic()
        connection.send_message(event_message(msg_id, {"type": "now", "data": now_snapshot(hass, entry)}))

    @callback
    def changed() -> None:
        if not state["open"] or state["timer"] is not None:
            return
        wait = THROTTLE_S - (time.monotonic() - state["last"])
        if wait <= 0:
            send()
            return

        @callback
        def later(_now: datetime) -> None:
            send()

        state["timer"] = async_call_later(hass, wait, later)

    @callback
    def close() -> None:
        state["open"] = False
        timer: CALLBACK_TYPE | None = state["timer"]
        if timer is not None:
            timer()
        for unsub in unsubs:
            unsub()
        unsubs.clear()

    @callback
    def unloaded() -> None:
        # Reload or removal: tell the panel, which subscribes again.
        if state["open"] and msg_id in connection.subscriptions:
            connection.send_message(event_message(msg_id, {"type": "unloaded"}))
        close()

    assert runtime.control is not None
    unsubs.append(runtime.control.async_add_listener(changed))
    if runtime.planner is not None:
        unsubs.append(runtime.planner.async_add_listener(changed))
    if runtime.appliances is not None:
        unsubs.append(runtime.appliances.async_add_listener(changed))
    for coordinator in runtime.coordinators.values():
        unsubs.append(coordinator.async_add_listener(changed))
    entry.async_on_unload(unloaded)

    connection.subscriptions[msg_id] = close
    connection.send_result(msg_id)
    send()


@websocket_command({vol.Required("type"): "zephyr/plan"})
@callback
def ws_plan(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Prices and plan per quarter, today 00:00 to the end of tomorrow (SPEC-ui §3.2)."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    planner = entry.runtime_data.planner
    if planner is None:
        tariffs = entry.runtime_data.tariffs
        if tariffs is not None and tariffs.tariffs_for(dt_util.now().date()).fixed is not None:
            # OPDRACHT-vast-contract-zonder-prijssensor F2-A: no plan needed, the battery keeps the
            # meter at zero. The panel explains it instead of an empty plan.
            connection.send_error(msg["id"], "fixed_contract", "A fixed contract needs no plan: the battery keeps the meter at zero")
            return
        connection.send_error(msg["id"], "no_price_source", "No price sensor chosen in the options")
        return
    connection.send_result(msg["id"], planner.view())


def _energy_available(runtime: Any) -> dict[str, float | None] | None:
    """``kwh`` above the floor, ``ac_kwh`` after the delivering losses, ``above_buffer_kwh`` above
    the planner's buffer (None without one). None when no set reports."""
    room = runtime.control.energy_room if runtime.control is not None else None
    if room is None:
        return None
    return {"kwh": room["available_kwh"], "ac_kwh": room["available_ac_kwh"], "above_buffer_kwh": room.get("above_buffer_kwh")}
