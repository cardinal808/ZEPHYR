"""The air conditioners the battery may not feed (B41, OPDRACHT-meerdere-aircos).

The options hold a list (``excluded_aircos``); per air conditioner an energy counter (needed),
optionally a power or current meter (W or A, recognised from the unit), a voltage meter (only
with a current meter; else 230 V), a climate entity and a floor. Installations from before the
list have one air conditioner in three loose options; that one is *airco 1*. Those options stay
the source for airco 1 (the HA options window edits them), so the list and the loose options
never disagree.

Pure Python, no Home Assistant.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from .degree_days import DEFAULT_COOLING_LIMIT_C

DEFAULT_MODES: Final = ("heat",)
"""A new air conditioner, and the shared list before it was per air conditioner."""
FIRST_ID: Final = "airco"
"""Id of airco 1: the id the single air conditioner always had (floors, hidden, cost log)."""
AIRCO: Final = "airco"
HEAT_PUMP: Final = "heat_pump"
EV: Final = "ev"
"""A charge point (OPDRACHT-ui-verbruiker-naam-per-soort): not from the battery by default, no
forecast on the outdoor temperature."""
QUOOKER: Final = "quooker"
"""A boiling-water tap: short bursts to keep the water hot. May use the battery by default, no
forecast on the outdoor temperature."""
OTHER: Final = "other"
BOILER_ELECTRIC: Final = "boiler_electric"
BOILER_HEATPUMP: Final = "boiler_heatpump"
"""OPDRACHT-ui-verbruikers-een-lijst §2: water heaters, planned as kWh per day (``plan_mode`` energy)."""
BOILERS: Final = (BOILER_ELECTRIC, BOILER_HEATPUMP)
KINDS: Final = (AIRCO, HEAT_PUMP, EV, QUOOKER, OTHER, BOILER_ELECTRIC, BOILER_HEATPUMP)
PLAN_NONE: Final = "none"
PLAN_ENERGY: Final = "energy"
"""ZEPHYR plans kWh per day for it (``plan_flexible`` of its own), in the cheapest hours or before ``ready_at``."""
"""OPDRACHT-verbruikers-temperatuur §1: the large consumers in the list (before 0.8.246 only air conditioners)."""
POWER: Final = "power"
CURRENT: Final = "current"
POWER_UNITS: Final = {"W": 1.0, "kW": 1000.0}
CURRENT_UNITS: Final = {"A": 1.0, "mA": 0.001}


@dataclass(frozen=True, slots=True)
class AircoConfig:
    id: str
    name: str
    """Empty for airco 1 from the loose options: the panel says *Airco*."""
    energy_entity: str
    power_entity: str | None = None
    voltage_entity: str | None = None
    climate_entity: str | None = None
    floor: str | None = None
    temperature: bool = False
    """OPDRACHT-verbruikers-temperatuur: forecast its use from the outdoor temperature (default off)."""
    heating_limit_c: float = 16.0
    cooling_limit_c: float = DEFAULT_COOLING_LIMIT_C
    """OPDRACHT-airco-koelgrens: above this it cools (only with a climate entity that can cool)."""
    outdoor_entity: str | None = None
    """An outdoor temperature sensor; None: the weather forecast entity (also for learning)."""
    kind: str = AIRCO
    """``airco``, ``heat_pump``, ``ev`` or ``other``; only an air conditioner has a climate entity and modes."""
    not_from_battery: bool = True
    """B41: the battery does not feed it (an air conditioner only in the blocked modes; without a
    climate entity always). Off: ordinary house use that may come from the battery, only forecast
    on its own (default for a heat pump and other consumers)."""
    excluded_modes: tuple[str, ...] = ("heat",)
    """OPDRACHT-airco-standen: the climate modes in which this air conditioner may not run from the
    battery. Empty: always from the battery (still counted and forecast). With a climate entity
    this is the choice itself: ``not_from_battery`` = any mode chosen."""
    extra_energy: tuple[str, ...] = ()
    """More counters of the same consumer (a heat pump's indoor unit, backup heater), added up: for
    learning its use, and (#888) for the exclusion (B41) and the kWh taken out of the house profile."""
    extra_power: tuple[str, ...] = ()
    """#888: more power meters (W/kW) of the same consumer (a backup heater), added to ``power_entity``."""
    irregular: bool | None = None
    """OPDRACHT-onregelmatige-verbruiker-niet-voorspellen: its use is not learned in the excluded
    profile (it still counts live as not from the battery); the planner knows it only by a
    reservation or plan. None: the default of the kind (on for a charge point)."""
    sets_breaker: str | tuple[str, ...] | None = None
    """Z8d: on the sets' breaker: ``L1``/``L2``/``L3`` (one phase), ``all`` (three phases, W ÷ 3
    per phase) or two phases (#646, W ÷ 2 on each); the sets charge only with what it leaves.
    Needs a power or current meter. See ``normal_breaker``."""
    by: str | None = None
    """``zephyr_control``: registered by ZEPHYR Control (SPEC-zephyr-control Z5); None: by the user."""
    plan_mode: str = PLAN_NONE
    """OPDRACHT-ui-verbruikers-een-lijst §2: ``energy`` = kWh per day planned by ZEPHYR."""
    power_w: float | None = None
    """W when it is on; None: learned."""
    kwh_per_day: float | None = None
    """kWh per day; None: learned (mean of the last 14 days)."""
    ready_at: tuple[str, ...] = ()
    """HH:MM, at most two: the energy of the day is ready by then (split over the moments); empty:
    the cheapest hours of the day (the thermostat decides whether it heats)."""
    interruptible: bool = True
    """False: one run (a heat-pump water heater)."""
    switch_entity: str | None = None
    switch_by_zephyr: bool = False
    """ZEPHYR switches ``switch_entity`` on and off as planned (only when chosen)."""

    @property
    def energy_entities(self) -> list[str]:
        return [self.energy_entity, *self.extra_energy]

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "energy_entity": self.energy_entity,
            "power_entity": self.power_entity,
            "voltage_entity": self.voltage_entity,
            "climate_entity": self.climate_entity,
            "floor": self.floor,
            "temperature": self.temperature,
            "heating_limit_c": self.heating_limit_c,
            "cooling_limit_c": self.cooling_limit_c,
            "outdoor_entity": self.outdoor_entity,
            "kind": self.kind,
            "not_from_battery": self.not_from_battery,
            "excluded_modes": list(self.excluded_modes),
            "energy_entities": self.energy_entities,
            "extra_power": list(self.extra_power),
            "irregular": self.irregular,
            "sets_breaker": breaker_value(self.sets_breaker),
            "by": self.by,
            "plan_mode": self.plan_mode,
            "power_w": self.power_w,
            "kwh_per_day": self.kwh_per_day,
            "ready_at": list(self.ready_at),
            "interruptible": self.interruptible,
            "switch_entity": self.switch_entity,
            "switch_by_zephyr": self.switch_by_zephyr,
        }


def is_irregular(consumer: AircoConfig) -> bool:
    """OPDRACHT-onregelmatige-verbruiker-niet-voorspellen: not predicted (default on for a charge point)."""
    return consumer.irregular if consumer.irregular is not None else consumer.kind == "ev"


BREAKER_PHASES: Final = ("L1", "L2", "L3", "all")
"""Z8d: the values of ``sets_breaker`` (one phase or all three; two phases: a list of them)."""
PHASES: Final = ("L1", "L2", "L3")


def breaker_phases(value: Any) -> tuple[str, ...]:
    """The phases of a ``sets_breaker`` value: a phase, ``all``, or a list of phases (#646)."""
    if value == "all":
        return PHASES
    if isinstance(value, str):
        return (value,) if value in PHASES else ()
    if isinstance(value, (list, tuple)):
        if "all" in value:
            return PHASES
        return tuple(p for p in PHASES if p in value)
    return ()


def normal_breaker(value: Any) -> str | tuple[str, ...] | None:
    """A ``sets_breaker`` value as kept: None, one phase (``L2``), ``all`` (three), or two phases."""
    phases = breaker_phases(value)
    if not phases:
        return None
    if len(phases) == 3:
        return "all"
    return phases[0] if len(phases) == 1 else phases


def breaker_value(value: Any) -> str | list[str] | None:
    """For JSON: a single phase or ``all`` as before; two phases as a list."""
    kept = normal_breaker(value)
    return list(kept) if isinstance(kept, tuple) else kept


def shared_breaker_w(consumer: Any, reading: float, kind: str | None, volts: float | None = None) -> dict[str, float]:
    """Z8d: per phase the W a consumer on the sets' breaker takes. ``reading`` is W (power) or A
    (current); A counts × the voltage (230 V) on each of its phases, W ÷ the number of phases."""
    phases = breaker_phases(consumer.sets_breaker)
    if not phases or kind is None:
        return {}
    volts = volts if volts and volts > 0 else 230.0
    per = max(0.0, reading) * volts if kind == CURRENT else max(0.0, reading) / len(phases)
    return {p: per for p in phases}


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _positive(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _limit(value: Any) -> float:
    try:
        limit = float(value)
    except (TypeError, ValueError):
        return 16.0
    return min(max(limit, 10.0), 22.0)


def _cool_limit(value: Any) -> float:
    try:
        limit = float(value)
    except (TypeError, ValueError):
        return 22.0
    return min(max(limit, 18.0), 28.0)


def aircos_from_options(
    options: Mapping[str, Any],
    *,
    energy_key: str,
    climate_key: str,
    list_key: str,
    modes_key: str = "excluded_hvac_modes",
) -> list[AircoConfig]:
    """The air conditioners in order; airco 1 takes its counter and climate entity from the
    loose options (``energy_key``/``climate_key``) when those are set.

    OPDRACHT-airco-standen: the modes per air conditioner. Stored before as one list for all
    (``modes_key``, default heat): an air conditioner without its own list gets that list when it
    was not fed from the battery, else none. Nothing changes for the user."""
    shared = options.get(modes_key)
    shared_modes = tuple(m for m in shared if isinstance(m, str)) if isinstance(shared, list) else DEFAULT_MODES
    energy, climate = _text(options.get(energy_key)), _text(options.get(climate_key))
    raw = options.get(list_key)
    items = [dict(i) for i in raw if isinstance(i, Mapping)] if isinstance(raw, list) else []
    out: list[AircoConfig] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        ident = _text(item.get("id")) or (FIRST_ID if index == 0 else f"airco_{index + 1}")
        if ident in seen:
            continue
        if index == 0:
            item["energy_entity"], item["climate_entity"] = energy, climate if energy else None
        counter = _text(item.get("energy_entity"))
        if counter is None:
            continue
        seen.add(ident)
        current = _text(item.get("power_entity"))
        kind = str(item["kind"]) if item.get("kind") in KINDS else AIRCO  # before 0.8.246: all air conditioners
        nfb = item.get("not_from_battery")
        nfb_old = bool(nfb) if isinstance(nfb, bool) else default_not_from_battery(kind)
        own = item.get("excluded_modes")
        modes: tuple[str, ...] = shared_modes if nfb_old else ()
        if isinstance(own, list):
            modes = tuple(dict.fromkeys(m for m in own if isinstance(m, str)))
        climate_entity = _text(item.get("climate_entity")) if kind == AIRCO else None
        # With a climate entity the modes are the choice; without one the switch stays (always out).
        not_fed = bool(modes) if kind == AIRCO and climate_entity else nfb_old
        extra_raw = item.get("energy_entities")
        extra = tuple(
            dict.fromkeys(e for e in (extra_raw if isinstance(extra_raw, list) else []) if isinstance(e, str) and e and e != counter)
        )
        power_raw = item.get("extra_power")
        extra_power = tuple(
            dict.fromkeys(e for e in (power_raw if isinstance(power_raw, list) else []) if isinstance(e, str) and e and e != current)
        )
        out.append(
            AircoConfig(
                id=ident,
                name=str(item.get("name") or ""),
                energy_entity=counter,
                power_entity=current,
                voltage_entity=_text(item.get("voltage_entity")) if current else None,
                climate_entity=climate_entity,
                floor=_text(item.get("floor")),
                kind=kind,
                not_from_battery=not_fed,
                excluded_modes=modes if kind == AIRCO else (),
                extra_energy=extra,
                extra_power=extra_power,
                # A car or a tap of boiling water does not follow the weather.
                temperature=bool(item.get("temperature")) and kind not in (EV, QUOOKER, *BOILERS),
                heating_limit_c=_limit(item.get("heating_limit_c")),
                cooling_limit_c=_cool_limit(item.get("cooling_limit_c")),
                outdoor_entity=_text(item.get("outdoor_entity")),
                sets_breaker=normal_breaker(item.get("sets_breaker")) if current else None,
                irregular=item["irregular"] if isinstance(item.get("irregular"), bool) else None,
                by=_text(item.get("by")),
                plan_mode=PLAN_ENERGY if item.get("plan_mode") == PLAN_ENERGY and kind not in (AIRCO, EV) else PLAN_NONE,
                power_w=_positive(item.get("power_w")),
                kwh_per_day=_positive(item.get("kwh_per_day")),
                ready_at=tuple(t[:5] for t in item.get("ready_at") or [] if isinstance(t, str) and len(t) >= 5)[:2],
                interruptible=bool(item["interruptible"]) if isinstance(item.get("interruptible"), bool) else kind != BOILER_HEATPUMP,
                switch_entity=_text(item.get("switch_entity")),
                switch_by_zephyr=bool(item.get("switch_by_zephyr")) and bool(_text(item.get("switch_entity"))),
            )
        )
    if not items and energy:
        out.append(
            AircoConfig(
                id=FIRST_ID,
                name="",
                energy_entity=energy,
                climate_entity=climate,
                excluded_modes=shared_modes,
                not_from_battery=bool(shared_modes) or climate is None,
            )
        )
    return out


def default_not_from_battery(kind: str) -> bool:
    """Whether a large consumer of ``kind`` is kept off the battery when nothing is chosen: an air
    conditioner and a charge point are, a heat pump, water heater or other is not. The one definition
    (REVIEW-audit-consistentie 3.5)."""
    return kind in (AIRCO, EV)


def not_from_battery(consumers: list[AircoConfig]) -> list[AircoConfig]:
    """The consumers the battery may not feed (B41): only these are excluded by the controller,
    counted apart in the cost log and kept out of the house profile."""
    return [c for c in consumers if c.not_from_battery]


def meter_kind(unit: Any, device_class: Any = None) -> str | None:
    """``power`` (W, kW), ``current`` (A, mA) or None for another unit (OPDRACHT §1b)."""
    if unit in POWER_UNITS:
        return POWER
    if unit in CURRENT_UNITS:
        return CURRENT
    if unit is None and device_class in (POWER, CURRENT):
        return str(device_class)
    return None


def meter_value(state: Any, unit: Any) -> float | None:
    """The reading in W (power) or A (current); None when not a number."""
    try:
        value = float(state)
    except (TypeError, ValueError):
        return None
    factor = POWER_UNITS.get(unit) or CURRENT_UNITS.get(unit) or 1.0
    return value * factor


# --- shared meters (multi-split; OPDRACHT-airco-gedeelde-meter) --------------------------------

POWER_DIFFERS: Final = "power_differs"
"""Same counter, another power meter: ZEPHYR uses the first one."""
POWER_SHARED: Final = "power_shared"
"""Same power meter, another counter: no group, the meter counts twice."""


@dataclass(frozen=True, slots=True)
class MeterGroup:
    """Air conditioners with the same counter: one outdoor unit, measured once."""

    key: str
    """The id of the first air conditioner of the group."""
    energy_entity: str
    power_entity: str | None
    voltage_entity: str | None
    members: tuple[AircoConfig, ...]
    extra_energy: tuple[str, ...] = ()
    """#888: the members' other counters, added to ``energy_entity``."""
    extra_power: tuple[str, ...] = ()
    """#888: the members' other power meters (W), added to ``power_entity``."""

    @property
    def climates(self) -> list[tuple[str, str]]:
        """(air conditioner id, climate entity) of the members that have one."""
        return [(a.id, a.climate_entity) for a in self.members if a.climate_entity]

    @property
    def all_have_climate(self) -> bool:
        return all(a.climate_entity for a in self.members)


def meter_groups(aircos: list[AircoConfig]) -> list[MeterGroup]:
    """One group per counter, in the order of the air conditioners; power and voltage meter of the first."""
    by_counter: dict[str, list[AircoConfig]] = {}
    for airco in aircos:
        by_counter.setdefault(airco.energy_entity, []).append(airco)
    groups: list[MeterGroup] = []
    for counter, members in by_counter.items():
        power = next((a.power_entity for a in members if a.power_entity), None)
        voltage = next((a.voltage_entity for a in members if a.voltage_entity), None)
        extra_energy = tuple(dict.fromkeys(e for a in members for e in a.extra_energy if e != counter))
        extra_power = tuple(dict.fromkeys(e for a in members for e in a.extra_power if e != power))
        groups.append(MeterGroup(members[0].id, counter, power, voltage, tuple(members), extra_energy, extra_power))
    return groups


def shared_with(aircos: list[AircoConfig]) -> dict[str, list[str]]:
    """Per air conditioner the others with the same counter (empty: its own meter)."""
    out: dict[str, list[str]] = {}
    for group in meter_groups(aircos):
        ids = [a.id for a in group.members]
        for airco_id in ids:
            out[airco_id] = [other for other in ids if other != airco_id]
    return out


def meter_warnings(aircos: list[AircoConfig]) -> dict[str, str]:
    """Per air conditioner a warning when meters are shared in a way that does not add up (§3)."""
    out: dict[str, str] = {}
    for group in meter_groups(aircos):
        powers = {a.power_entity for a in group.members if a.power_entity}
        if len(powers) > 1:
            for a in group.members:
                if a.power_entity and a.power_entity != group.power_entity:
                    out[a.id] = POWER_DIFFERS
    by_power: dict[str, set[str]] = {}
    for a in aircos:
        if a.power_entity:
            by_power.setdefault(a.power_entity, set()).add(a.energy_entity)
    for a in aircos:
        if a.power_entity and len(by_power[a.power_entity]) > 1:
            out.setdefault(a.id, POWER_SHARED)
    return out


# --- one outdoor unit, several meters (OPDRACHT-airco-buitenunit-stroom) -------------------------

EQUAL_WINDOW: Final = 1800.0
"""s: readings over the last 30 minutes."""
EQUAL_MIN: Final = 20
"""Equal readings in the window before two meters are one outdoor unit."""
EQUAL_NONZERO: Final = 5
"""Of which this many above ``EQUAL_FLOOR``: two meters that are both 0 say nothing."""
EQUAL_FLOOR: Final = 0.05
"""For the tolerance only: below this two readings are compared absolutely, not relatively."""
LOAD_FLOOR: Final = {POWER: 50.0, CURRENT: 0.3}
"""A real load (OPDRACHT-gedeelde-meter-vals-positief): only a reading at least this high is evidence
of one unit; equal at 0 or at a standby trickle (two idle plugs) proves nothing."""
VARY: Final = 0.05
"""The evidence must move: the highest load sample at least 5 % above the lowest (one outdoor unit
moves both meters; two constant values do not count)."""
OUTDOOR_KINDS: Final = ("airco", "heat_pump")
"""Only these kinds can share an outdoor unit found by readings; any kind by the configuration."""
EQUAL_TOLERANCE: Final = 0.005
"""Relative: equal within 0.5 %."""
SAMPLE_EVERY: Final = 30.0
"""s between two samples of a pair."""
DIFF_HOLD: Final = 60.0
"""s a difference must last to count: two meters of one unit update a few seconds apart."""
EQUAL_READINGS: Final = "equal_readings"
SAME_DEVICE: Final = "same_device"
SAME_ENTITY: Final = "same_entity"


class PowerShare:
    """Meters (per meter group) that report the same outdoor unit: always the same reading.

    ``observe`` takes the readings of all meters now (W or A, None when away); a pair is one unit
    after ``EQUAL_MIN`` equal samples in 30 minutes, ``EQUAL_NONZERO`` of them not 0, and no
    difference that lasted ``DIFF_HOLD``. A lasting difference splits it at once."""

    def __init__(self) -> None:
        self._samples: dict[tuple[str, str], list[tuple[float, float | None]]] = {}
        """Per pair: (time, the load reading when it was a real load, else None)."""
        self._last: dict[tuple[str, str], float] = {}
        self._diff_since: dict[tuple[str, str], float] = {}
        self.fixed: dict[tuple[str, str], str] = {}
        """Pairs known from the configuration (``same_entity``, ``same_device``)."""

    def observe(
        self,
        now: float,
        readings: Mapping[str, float | None],
        floors: Mapping[str, float] | None = None,
        kinds: Mapping[str, str] | None = None,
    ) -> None:
        """``floors``: per key the reading of a real load (``LOAD_FLOOR`` of its meter kind; 50 W when
        not given). ``kinds``: per key the consumer kind; two different kinds are never paired."""
        keys = sorted(k for k, v in readings.items() if v is not None)
        for i, a in enumerate(keys):
            for b in keys[i + 1 :]:
                pair = (a, b)
                if kinds is not None and kinds.get(a) != kinds.get(b):
                    continue
                va, vb = float(readings[a] or 0.0), float(readings[b] or 0.0)
                floor = min((floors or {}).get(a, LOAD_FLOOR[POWER]), (floors or {}).get(b, LOAD_FLOOR[POWER]))
                if (va >= floor) != (vb >= floor):
                    # One runs, the other is idle: not one unit, at once (no waiting for DIFF_HOLD).
                    self._samples[pair] = []
                    self._diff_since.pop(pair, None)
                    continue
                equal = abs(va - vb) <= EQUAL_TOLERANCE * max(abs(va), abs(vb), EQUAL_FLOOR)
                if not equal:
                    since = self._diff_since.setdefault(pair, now)
                    if now - since >= DIFF_HOLD:
                        self._samples[pair] = []  # a real difference: not one unit
                    continue
                self._diff_since.pop(pair, None)
                if now - self._last.get(pair, -SAMPLE_EVERY) < SAMPLE_EVERY:
                    continue
                self._last[pair] = now
                load = max(va, vb) if max(va, vb) >= floor else None
                samples = [s for s in self._samples.get(pair, []) if now - s[0] <= EQUAL_WINDOW]
                samples.append((now, load))
                self._samples[pair] = samples

    def _shared(self, pair: tuple[str, str]) -> bool:
        samples = self._samples.get(pair, [])
        loads = [v for _, v in samples if v is not None]
        return len(samples) >= EQUAL_MIN and len(loads) >= EQUAL_NONZERO and max(loads) >= min(loads) * (1 + VARY)

    def pairs(self) -> dict[tuple[str, str], str]:
        """The pairs that are one unit, with how that was found."""
        out = dict(self.fixed)
        for pair in self._samples:
            if pair not in out and self._shared(pair):
                out[pair] = EQUAL_READINGS
        return out

    def groups(self) -> list[tuple[list[str], str]]:
        """Connected keys (two or more), sorted, with how (the configuration before readings)."""
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            while parent.setdefault(x, x) != x:
                x = parent[x]
            return x

        found = self.pairs()
        for a, b in found:
            parent[find(a)] = find(b)
        members: dict[str, list[str]] = {}
        for key in parent:
            members.setdefault(find(key), []).append(key)
        out = []
        for keys in members.values():
            if len(keys) > 1:
                hows = {how for (a, b), how in found.items() if a in keys}
                how = next((h for h in (SAME_ENTITY, SAME_DEVICE) if h in hows), EQUAL_READINGS)
                out.append((sorted(keys), how))
        return sorted(out)


def configured_power_pairs(groups: list[MeterGroup], device_of: Mapping[str, str | None]) -> dict[tuple[str, str], str]:
    """Meter groups whose power meter is the same entity, or on the same device (outdoor unit)."""
    out: dict[tuple[str, str], str] = {}
    with_meter = [g for g in groups if g.power_entity]
    for i, a in enumerate(with_meter):
        for b in with_meter[i + 1 :]:
            pair = tuple(sorted((a.key, b.key)))
            if a.power_entity == b.power_entity:
                out[pair] = SAME_ENTITY  # type: ignore[index]
            elif (device := device_of.get(a.power_entity or "")) is not None and device == device_of.get(b.power_entity or ""):
                out[pair] = SAME_DEVICE  # type: ignore[index]
    return out


def appliance_doubles(
    plugs: Mapping[str, str], consumers: Sequence[AircoConfig], device_of: Mapping[str, str] | None = None
) -> dict[str, AircoConfig]:
    """OPDRACHT-apparaat-en-grote-verbruiker-dubbel: per appliance (id → its plug's power entity)
    the large consumer measuring the same thing: the same entity as one of its meters, or an
    entity of the same HA device (``device_of``: entity → device id). The first match counts."""
    devices = device_of or {}
    out: dict[str, AircoConfig] = {}
    for appliance_id, plug in plugs.items():
        if not plug:
            continue
        device = devices.get(plug)
        for consumer in consumers:
            entities = {e for e in (consumer.power_entity, *consumer.energy_entities, *consumer.extra_power) if e}
            if plug in entities or (device is not None and any(devices.get(e) == device for e in entities)):
                out[appliance_id] = consumer
                break
    return out


def learned_sparse(members: tuple[AircoConfig, ...] | list[AircoConfig]) -> bool:
    """OPDRACHT-onregelmatige-verbruiker-niet-voorspellen §2: a meter without an air conditioner, a
    heat pump or a consumer that follows the temperature on it is learned in the sparse profile (an hour only when it ran on most days); the
    temperature-driven ones keep their plain mean, with the temperature correction on top."""
    return all(a.kind not in OUTDOOR_KINDS and not a.temperature for a in members)


def consumer_doubles(items: Sequence[Mapping[str, Any]], device_of: Mapping[str, str] | None = None) -> dict[str, str]:
    """OPDRACHT-verbruikers-dubbel-herkennen §2: large consumers that measure the same device, as
    ``{dropped id: kept id}``. A pair: the same climate entity, a shared meter entity, or meters of
    the same HA device (``device_of``: entity → device id). Two with different climate entities are
    never a pair (indoor units of one multi-split). The user's own one is kept (not ``by``), else
    the first. Counted once: the dropped one is left out where use is counted."""
    devices = device_of or {}

    def meters(item: Mapping[str, Any]) -> set[str]:
        return {
            str(e)
            for e in (
                item.get("energy_entity"),
                *(item.get("energy_entities") or []),
                item.get("power_entity"),
                *(item.get("extra_power") or []),
            )
            if e
        }

    def pair(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
        ca, cb = a.get("climate_entity"), b.get("climate_entity")
        if ca and cb:
            return bool(ca == cb)
        ma, mb = meters(a) | ({ca} if ca else set()), meters(b) | ({cb} if cb else set())
        if meters(a) & meters(b):
            return True
        da = {devices[e] for e in ma if e in devices}
        return bool(da & {devices[e] for e in mb if e in devices})

    out: dict[str, str] = {}
    listed = [i for i in items if i.get("id")]
    for index, a in enumerate(listed):
        for b in listed[index + 1 :]:
            ia, ib = str(a["id"]), str(b["id"])
            if ia in out or ib in out or not pair(a, b):
                continue
            if a.get("by") and not b.get("by"):
                out[ia] = ib
            else:
                out[ib] = ia
    return out
