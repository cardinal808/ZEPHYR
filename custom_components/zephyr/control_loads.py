"""Loads of ZEPHYR Control in Home Assistant (SPEC-zephyr-control Z5).

``zephyr.register_load`` / ``unregister_load`` put a device Control drives in the list of large
consumers (``core.control_loads``); a change reloads ZEPHYR once, like saving the list in the
panel. The event ``zephyr_control_state`` says what such a load does now and who switched it; the
last one per load is in ``zephyr.get_plan`` → ``control``, in the diagnostics and on the entities
of a flexible load.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from .const import CONF_EXCLUDED_AIRCOS, CONF_EXCLUDED_CLIMATE, CONF_EXCLUDED_ENERGY, DOMAIN, LOGGER
from .core.aircos import default_not_from_battery
from .core.control_loads import ControlStates, LoadError, LoadRegistration, Registered, register, unregister

EVENT_CONTROL_STATE: Final = "zephyr_control_state"


def _stored(entry: Any) -> tuple[Any, str | None, str | None]:
    """The list of large consumers and airco 1's loose options, from where they live now (step 3)."""
    from .consumer_store import effective_options

    options = effective_options(entry)
    return options.get(CONF_EXCLUDED_AIRCOS), options.get(CONF_EXCLUDED_ENERGY), options.get(CONF_EXCLUDED_CLIMATE)


def _apply(hass: HomeAssistant, entry: Any, result: Registered) -> None:
    if not result.changed:
        return
    from .consumer_store import migrated, write_items

    if migrated(entry):
        write_items(hass, entry, result.items)
        hass.config_entries.async_schedule_reload(entry.entry_id)
        return
    options = dict(entry.options)
    options[CONF_EXCLUDED_AIRCOS] = result.items
    for key, value in ((CONF_EXCLUDED_ENERGY, result.first_energy), (CONF_EXCLUDED_CLIMATE, result.first_climate)):
        if value:
            options[key] = value
        else:
            options.pop(key, None)
    hass.config_entries.async_update_entry(entry, options=options)
    hass.config_entries.async_schedule_reload(entry.entry_id)


def register_load(hass: HomeAssistant, entry: Any, req: LoadRegistration) -> dict[str, Any]:
    for key in ("energy_entity", "power_entity"):
        entity = getattr(req, key)
        if entity and hass.states.get(entity) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entity_not_found", translation_placeholders={"entity": entity}
            )
    from .consumer_store import device_map, item_entities

    stored = _stored(entry)
    raw = [i for i in stored[0] or [] if isinstance(i, dict)]
    device_of = device_map(hass, [*item_entities(raw), stored[1], stored[2], req.energy_entity, req.power_entity])
    try:
        result = register(*stored, req, device_of)
    except LoadError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key=str(err), translation_placeholders={"load": req.load}
        ) from err
    _apply(hass, entry, result)
    if result.changed:
        LOGGER.info("Load %s registered by ZEPHYR Control (%s)", result.load, req.kind)
    elif result.known and result.load != req.load:
        # OPDRACHT-verbruikers-dubbel-herkennen §4: no second consumer for the same device.
        LOGGER.info("Load %s of ZEPHYR Control is the user's consumer %s: nothing added", req.load, result.load)
    # Control's check before it reports a plan (OPDRACHT-control-evcc-adapter §3): is the consumer
    # kept off the battery, and does it have a power meter? For the user's own consumer (known) as
    # ZEPHYR reads it now; for a new one as registered.
    control = entry.runtime_data.control if getattr(entry, "runtime_data", None) is not None else None
    consumer = next((c for c in control.consumers if c.id == result.load), None) if control is not None else None
    if consumer is not None and not result.changed:
        nfb, has_power, breaker = consumer.not_from_battery, consumer.power_entity is not None, consumer.sets_breaker
    else:
        item = next((i for i in result.items if i.get("id") == result.load), {})
        nfb = (
            item["not_from_battery"] if isinstance(item.get("not_from_battery"), bool) else default_not_from_battery(str(item.get("kind")))
        )
        has_power = bool(item.get("power_entity"))
        breaker = item.get("sets_breaker")
    return {
        "load": result.load,
        "known": result.known,
        "changed": result.changed,
        "reload": result.changed,
        "not_from_battery": nfb,
        "has_power": has_power,
        "sets_breaker": breaker,
    }


def unregister_load(hass: HomeAssistant, entry: Any, load: str) -> dict[str, Any]:
    result = unregister(*_stored(entry), load)
    _apply(hass, entry, result)
    if result.changed:
        LOGGER.info("Load %s removed by ZEPHYR Control", load)
    return {"load": load, "changed": result.changed, "reload": result.changed}


class ControlStateListener:
    """Keeps the last ``zephyr_control_state`` per load."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.states = ControlStates()
        self._listeners: list[Callable[[], None]] = []

    def async_start(self) -> Callable[[], None]:
        return self.hass.bus.async_listen(EVENT_CONTROL_STATE, self._on_event)

    @callback
    def _on_event(self, event: Event[Any]) -> None:
        load = self.states.report(event.data, dt_util.utcnow())
        if load is None:
            LOGGER.debug("zephyr_control_state ignored: %s", {k: event.data.get(k) for k in ("load", "state", "by")})
            return
        for listener in list(self._listeners):
            listener()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def view(self) -> dict[str, Any]:
        return self.states.view()


CONTROL_DOMAIN: Final = "zephyr_control"


def control_loaded(hass: HomeAssistant) -> bool:
    """ZEPHYR Control is installed and loaded (a load of it can only be removed there then)."""
    from homeassistant.config_entries import ConfigEntryState

    return any(e.state is ConfigEntryState.LOADED for e in hass.config_entries.async_entries(CONTROL_DOMAIN))


def contract_consumers(hass: HomeAssistant, entry: Any) -> list[dict[str, Any]]:
    """``zephyr.get_consumers``: every large consumer (also the second one of a pair on one device),
    with its meters, the HA device of its counter and whether ``register_load`` made it."""
    from .consumer_store import device_map, effective_options
    from .core.aircos import aircos_from_options

    consumers = aircos_from_options(
        effective_options(entry), energy_key=CONF_EXCLUDED_ENERGY, climate_key=CONF_EXCLUDED_CLIMATE, list_key=CONF_EXCLUDED_AIRCOS
    )
    devices = device_map(hass, [c.energy_entity for c in consumers])
    return [
        {
            "id": c.id,
            "name": c.name,
            "kind": c.kind,
            "energy_entity": c.energy_entity or None,
            "power_entity": c.power_entity,
            # #888: its other counters and power meters (a backup heater), added to the two above.
            "extra_energy": list(c.extra_energy),
            "extra_power": list(c.extra_power),
            "climate_entity": c.climate_entity,
            "device_id": devices.get(c.energy_entity),
            "registered": bool(c.by),
            "not_from_battery": c.not_from_battery,
            "has_power": c.power_entity is not None or bool(c.extra_power),
        }
        for c in consumers
    ]
