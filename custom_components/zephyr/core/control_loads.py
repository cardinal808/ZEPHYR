"""Loads another integration drives (SPEC-zephyr-control Z5): ``zephyr.register_load``.

ZEPHYR Control (or an automation) announces a device it switches: an EV charger, a heat pump, a
boiler. It becomes a large consumer in the list ``excluded_aircos``, marked ``by:
zephyr_control``, so the house profile, the controller (*not from the battery*) and the cost log
count it like a consumer the user added in the panel. The user sets the device up in one place:
in Control.

A consumer the user already has in ZEPHYR with the same energy counter is not added again: the
answer gives its id, so Control uses that one. A consumer of the user is never changed or removed
here; only the ones Control added.

The first item of the list is *airco 1*: its counter and climate entity also live in two loose
options (``aircos.aircos_from_options``). This module keeps both in step.

Also the states Control reports (event ``zephyr_control_state``): what a load does now and who
switched it.

Pure Python, no Home Assistant.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

from .aircos import FIRST_ID, KINDS, default_not_from_battery
from .degree_days import DEFAULT_COOLING_LIMIT_C

BY_CONTROL: Final = "zephyr_control"
"""Marker on a large consumer that ZEPHYR Control registered."""
STATES: Final = ("running", "paused", "off", "blocked")
"""``blocked``: Control may not start it (door open, remote start off, car not connected)."""
SWITCHED_BY: Final = ("control", "user", "other")
"""``user``: by hand (in Control, the app or on the device); ``other``: another integration (EVCC)."""


class LoadError(ValueError):
    """A registration that cannot be done; the message is a translation key."""


@dataclass(frozen=True, slots=True)
class LoadRegistration:
    load: str
    kind: str
    energy_entity: str
    power_entity: str | None = None
    not_from_battery: bool | None = None
    """None: the default of the kind (an air conditioner and a charge point not, others may)."""
    name: str | None = None
    sets_breaker: str | None = None
    """Z8d: on the sets' breaker (``L1``/``L2``/``L3``/``all``, or ``none`` to clear); None: unchanged."""


@dataclass(frozen=True, slots=True)
class Registered:
    items: list[dict[str, Any]]
    first_energy: str | None
    first_climate: str | None
    load: str
    """The id to use: the registered one, or the user's consumer with the same counter."""
    known: bool
    """The counter was already a consumer of the user: nothing was added."""
    changed: bool


def _items(raw: Any) -> list[dict[str, Any]]:
    return [dict(i) for i in raw if isinstance(i, Mapping)] if isinstance(raw, list) else []


def _with_first(items: list[dict[str, Any]], energy: str | None, climate: str | None) -> list[dict[str, Any]]:
    """The list as the consumers are read: airco 1 from the loose options (also when the list is
    still empty, an installation from before the list)."""
    if not items:
        return [{"id": FIRST_ID, "name": "", "energy_entity": energy, "climate_entity": climate}] if energy else []
    first = dict(items[0])
    first["energy_entity"], first["climate_entity"] = energy, climate if energy else None
    return [first, *items[1:]]


def _first(items: list[dict[str, Any]]) -> tuple[str | None, str | None]:
    if not items:
        return None, None
    return items[0].get("energy_entity") or None, items[0].get("climate_entity") or None


def _same_device(item: Mapping[str, Any], req: LoadRegistration, device_of: Mapping[str, str]) -> bool:
    """OPDRACHT-verbruikers-dubbel-herkennen §1: the user's consumer measures the same device as the
    request: the same power meter, or an entity of the same HA device as the request's meters."""
    if req.power_entity and req.power_entity == item.get("power_entity"):
        return True
    wanted = {device_of[e] for e in (req.energy_entity, req.power_entity) if e and e in device_of}
    if not wanted:
        return False
    entities = (item.get("energy_entity"), *(item.get("energy_entities") or []), item.get("power_entity"), item.get("climate_entity"))
    return any(e and device_of.get(e) in wanted for e in entities)


def register(
    raw_items: Any, energy: str | None, climate: str | None, req: LoadRegistration, device_of: Mapping[str, str] | None = None
) -> Registered:
    """``raw_items``: the stored list; ``energy``/``climate``: the loose options of airco 1;
    ``device_of``: entity → HA device id (for recognising the user's consumer of the same device)."""
    if req.kind not in KINDS:
        raise LoadError("bad_kind")
    if not req.load or req.load == FIRST_ID:
        raise LoadError("load_taken")
    before = _with_first(_items(raw_items), energy, climate)
    items = [dict(i) for i in before]
    own = next((i for i in items if i.get("id") == req.load), None)
    # The main counter, or one of the extra counters the user added to a consumer.
    same_meter = next(
        (i for i in items if i.get("energy_entity") == req.energy_entity or req.energy_entity in (i.get("energy_entities") or [])),
        None,
    )
    if same_meter is not None and same_meter.get("by") != BY_CONTROL:
        # The user's own consumer: Control uses its id, ZEPHYR changes nothing.
        return Registered(items, *_first(items), load=str(same_meter.get("id")), known=True, changed=False)
    if same_meter is None:
        # Another counter, but the user's consumer of the same device (power meter, climate, device).
        same_device = next((i for i in items if i.get("by") != BY_CONTROL and _same_device(i, req, device_of or {})), None)
        if same_device is not None:
            return Registered(items, *_first(items), load=str(same_device.get("id")), known=True, changed=False)
    if own is not None and own.get("by") != BY_CONTROL:
        raise LoadError("load_taken")
    if same_meter is not None and same_meter is not own:
        raise LoadError("meter_taken")  # another load of Control has this counter
    nfb = req.not_from_battery if req.not_from_battery is not None else default_not_from_battery(req.kind)
    item = {
        "id": req.load,
        "name": req.name or (own or {}).get("name") or req.load,
        "energy_entity": req.energy_entity,
        "power_entity": req.power_entity,
        "voltage_entity": None,
        "climate_entity": None,
        "floor": (own or {}).get("floor"),
        "outdoor_entity": None,
        "kind": req.kind,
        "not_from_battery": nfb,
        "excluded_modes": [],
        "temperature": False,
        "heating_limit_c": 16.0,
        "cooling_limit_c": DEFAULT_COOLING_LIMIT_C,
        "energy_entities": [req.energy_entity],
        "by": BY_CONTROL,
    }
    if own is not None:
        # Fields the user set in the panel on this consumer stay (floor, temperature, limits, irregular).
        kept = (
            "floor",
            "temperature",
            "heating_limit_c",
            "cooling_limit_c",
            "outdoor_entity",
            "voltage_entity",
            "sets_breaker",
            "irregular",
        )
        for key in kept:
            if key in own:
                item[key] = own[key]
    if req.sets_breaker is not None:
        item["sets_breaker"] = None if req.sets_breaker == "none" else req.sets_breaker
    if own is not None:
        items[items.index(own)] = item
    else:
        items.append(item)
    return Registered(items, *_first(items), load=req.load, known=False, changed=items != before)


def unregister(raw_items: Any, energy: str | None, climate: str | None, load: str) -> Registered:
    """Removes a consumer Control registered; one of the user stays (``changed`` False)."""
    items = _with_first(_items(raw_items), energy, climate)
    kept = [i for i in items if not (i.get("id") == load and i.get("by") == BY_CONTROL)]
    return Registered(kept, *_first(kept), load=load, known=False, changed=len(kept) != len(items))


def registered(raw_items: Any) -> list[str]:
    """Ids of the consumers Control registered."""
    return [str(i.get("id")) for i in _items(raw_items) if i.get("by") == BY_CONTROL]


@dataclass(slots=True)
class ControlState:
    state: str
    power_w: float | None
    by: str
    at: datetime

    def as_dict(self) -> dict[str, Any]:
        return {"state": self.state, "power_w": self.power_w, "by": self.by, "at": self.at.isoformat()}


@dataclass(slots=True)
class ControlStates:
    """The last state Control reported per load."""

    loads: dict[str, ControlState] = field(default_factory=dict)

    def report(self, data: Mapping[str, Any], now: datetime) -> str | None:
        """Takes a ``zephyr_control_state`` event; returns the load, or None for a malformed one."""
        load, state = data.get("load"), data.get("state")
        if not isinstance(load, str) or not load or len(load) > 64 or state not in STATES:
            return None
        by = data.get("by") if data.get("by") in SWITCHED_BY else "control"
        power = data.get("power_w")
        power_w = float(power) if isinstance(power, (int, float)) and not isinstance(power, bool) else None
        self.loads[load] = ControlState(str(state), power_w, str(by), now)
        return load

    def view(self) -> dict[str, Any]:
        return {k: v.as_dict() for k, v in self.loads.items()}
