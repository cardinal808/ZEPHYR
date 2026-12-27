"""Flexible loads: an amount of energy before a deadline (SPEC-zephyr-control Z2).

An EV charger, a heat-pump buffer or a boiler needs X kWh before a time, at a power between a
minimum and a maximum, in steps. ZEPHYR places it in the cheapest quarters (the solar left over
counts at the export price it would not earn), within the grid limits left after the house, and
adds it to the horizon as a load the battery does not feed (as an air conditioner, B41). The
battery plan then sees the grid room that is left and does not charge above the limit at the
same time.

Pure Python.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Final

from .aircos import POWER, AircoConfig, shared_breaker_w
from .forecast_plan import QUARTER, HorizonSlot
from .planner import GridLimit

ANY: Final = "any"
SOLAR_ONLY: Final = "solar_only"
SOURCES: Final = (ANY, SOLAR_ONLY)
REACHED_KWH: Final = 0.01
HOLD_SAVING_EUR: Final = 0.05
"""A run that has started moves only for at least this much less cost (SPEC-zephyr-control §4.2.4)."""
HOURS: Final = QUARTER.total_seconds() / 3600
SAVING_SHOW_EUR: Final = 0.10
"""Z9: a cheaper plan for a fixed load is reported from this saving on (smaller is noise)."""


BATTERY_FREE: Final = "free"
BATTERY_NO_CHARGE: Final = "no_charge"
BATTERY_HOLD: Final = "hold"
BATTERY_LIMIT: Final = "limit"
BATTERY_RULES: Final = (BATTERY_FREE, BATTERY_NO_CHARGE, BATTERY_HOLD, BATTERY_LIMIT)


@dataclass(frozen=True, slots=True)
class FlexRequest:
    """What a flexible load needs (``zephyr.plan_flexible``)."""

    load: str
    energy_kwh: float
    deadline: datetime
    max_w: float
    min_w: float = 0.0
    earliest: datetime | None = None
    step_w: float = 0.0
    interruptible: bool = True
    min_block_min: int = 15
    source: str = ANY
    fixed_blocks: tuple[tuple[datetime, datetime, float], ...] = ()
    """(start, end, W) planned by another planner (EVCC; IDEE-evcc-plan-in-zephyr Z8): ZEPHYR does
    not place these, it plans the batteries around them."""
    origin: str | None = None
    """Who planned ``fixed_blocks`` (``evcc``), for the display."""
    consumer: str | None = None
    """The large consumer (id) this load is: its use is then not learned in the excluded profile."""
    battery: str = BATTERY_FREE
    """Z8b: what the battery does in the fixed blocks: ``free`` (the planner chooses), ``no_charge``
    (no grid charging; solar may), ``hold`` (no grid charging and no delivering) or ``limit``
    (grid charging at most ``battery_max_charge_w``)."""
    battery_max_charge_w: float | None = None
    """Z8b ``limit``: total W the batteries may charge from the grid in the blocks."""
    battery_max_charge_w_per_set: float | None = None
    """OPDRACHT-suggesties S3: ``limit`` per set (W); ``battery_max_charge_w`` is then their sum."""
    released_at: datetime | None = None
    """Z8e: the load was done (its meter near 0 W after it drew): from here on its fixed blocks and
    their battery rule no longer count. A new request for the load clears it."""

    @property
    def fixed(self) -> bool:
        return bool(self.fixed_blocks)

    def as_dict(self) -> dict[str, Any]:
        return {
            "load": self.load,
            "energy_kwh": self.energy_kwh,
            "deadline": self.deadline.isoformat(),
            "max_w": self.max_w,
            "min_w": self.min_w,
            "earliest": self.earliest.isoformat() if self.earliest else None,
            "step_w": self.step_w,
            "interruptible": self.interruptible,
            "min_block_min": self.min_block_min,
            "source": self.source,
            "fixed_blocks": [{"start": a.isoformat(), "end": b.isoformat(), "power_w": w} for a, b, w in self.fixed_blocks],
            "origin": self.origin,
            "consumer": self.consumer,
            "battery": self.battery,
            "battery_max_charge_w": self.battery_max_charge_w,
            "battery_max_charge_w_per_set": self.battery_max_charge_w_per_set,
            "released_at": self.released_at.isoformat() if self.released_at else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FlexRequest:
        return cls(
            load=str(data["load"]),
            energy_kwh=float(data["energy_kwh"]),
            deadline=datetime.fromisoformat(str(data["deadline"])),
            max_w=float(data["max_w"]),
            min_w=float(data.get("min_w") or 0.0),
            earliest=datetime.fromisoformat(str(data["earliest"])) if data.get("earliest") else None,
            step_w=float(data.get("step_w") or 0.0),
            interruptible=bool(data.get("interruptible", True)),
            min_block_min=int(data.get("min_block_min") or 15),
            source=str(data.get("source") or ANY),
            fixed_blocks=tuple(
                (datetime.fromisoformat(str(b["start"])), datetime.fromisoformat(str(b["end"])), float(b["power_w"]))
                for b in data.get("fixed_blocks") or []
            ),
            origin=str(data["origin"]) if data.get("origin") else None,
            consumer=str(data["consumer"]) if data.get("consumer") else None,
            battery=str(data.get("battery") or BATTERY_FREE) if data.get("battery") in BATTERY_RULES else BATTERY_FREE,
            battery_max_charge_w=float(data["battery_max_charge_w"]) if data.get("battery_max_charge_w") is not None else None,
            battery_max_charge_w_per_set=(
                float(data["battery_max_charge_w_per_set"]) if data.get("battery_max_charge_w_per_set") is not None else None
            ),
            released_at=datetime.fromisoformat(str(data["released_at"])) if data.get("released_at") else None,
        )

    def effective(self) -> FlexRequest:
        """Z8e: the request as the planner and the control use it: after ``released_at`` no fixed
        blocks (the one running then ends there)."""
        if self.released_at is None or not self.fixed_blocks:
            return self
        cut = self.released_at
        blocks = tuple((a, min(b, cut), w) for a, b, w in self.fixed_blocks if a < cut and min(b, cut) > a)
        return replace(self, fixed_blocks=blocks)


@dataclass(slots=True)
class FlexPlan:
    """Where a flexible load runs: kWh per quarter, as blocks, with what it costs."""

    load: str
    need_kwh: float
    quarters: dict[datetime, float] = field(default_factory=dict)
    cost: float = 0.0
    fixed: bool = False
    origin: str | None = None
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    """Z9 (feature ``plan_feedback``): where fixed blocks and the house go over the grid limit."""
    battery: str = "free"
    """Z8b: the battery rule of the fixed blocks."""
    battery_max_charge_w: float | None = None
    battery_max_charge_w_per_set: float | None = None
    solar_kwh: float = 0.0
    """kWh of the plan from solar left over after the house (Z9)."""
    best: FlexPlan | None = None
    """Z9: what ZEPHYR would choose for the same kWh between ``earliest`` (else now) and the
    deadline, within the grid room (None: no such plan, or nothing left to charge)."""
    hours: dict[datetime, float] = field(default_factory=dict)
    """Hours of a quarter the plan covers, where less than a whole quarter (the quarter of now)."""

    def kw_of(self, start: datetime) -> float:
        """kW in the quarter at ``start``: its kWh over the part of the quarter the plan covers, so a
        plan made halfway through a quarter keeps the power of that quarter."""
        hours = self.hours.get(start, HOURS)
        return self.quarters.get(start, 0.0) / hours if hours > 0 else 0.0

    def put(self, start: datetime, kwh: float, hours: float = HOURS) -> None:
        self.quarters[start] = kwh
        if hours < HOURS - 1e-9:
            self.hours[start] = hours
        else:
            self.hours.pop(start, None)

    @property
    def saving(self) -> float:
        """Z9: € the fixed plan costs more than ``best`` (0 without one or when it is not cheaper)."""
        return max(self.cost - self.best.cost, 0.0) if self.best is not None else 0.0

    def feedback(self) -> dict[str, Any]:
        """Z9: the feedback on a fixed plan (``get_plan``, the event and the sensor)."""
        shown = self.best is not None and self.saving >= SAVING_SHOW_EUR
        return {
            "conflicts": self.conflicts,
            "cost": round(self.cost, 2),
            "solar_kwh": round(self.solar_kwh, 3),
            "saving": round(self.saving, 2),
            "best": (
                {"blocks": self.best.blocks(), "cost": round(self.best.cost, 2), "solar_kwh": round(self.best.solar_kwh, 3)}
                if shown and self.best is not None
                else None
            ),
        }

    @property
    def kwh(self) -> float:
        return sum(self.quarters.values())

    @property
    def reachable(self) -> bool:
        return self.kwh >= self.need_kwh - REACHED_KWH

    def blocks(self) -> list[dict[str, Any]]:
        """Consecutive quarters at the same power as one block."""
        out: list[dict[str, Any]] = []
        for start in sorted(self.quarters):
            power = round(self.kw_of(start) * 1000)
            last = out[-1] if out else None
            if last is not None and last["_end"] == start and last["power_w"] == power:
                last["_end"] = start + QUARTER
                continue
            out.append({"_start": start, "_end": start + QUARTER, "power_w": power})
        return [{"start": b["_start"].isoformat(), "end": b["_end"].isoformat(), "power_w": b["power_w"]} for b in out]

    def power_at(self, moment: datetime) -> float:
        """Planned W in the quarter of ``moment`` (0 outside the blocks)."""
        start = moment.replace(minute=moment.minute - moment.minute % 15, second=0, microsecond=0)
        return self.kw_of(start) * 1000

    def as_dict(self) -> dict[str, Any]:
        return {
            "load": self.load,
            **(
                {
                    "fixed": True,
                    "origin": self.origin,
                    **self.feedback(),
                    "battery": self.battery,
                    "battery_max_charge_w": self.battery_max_charge_w,
                    "battery_max_charge_w_per_set": self.battery_max_charge_w_per_set,
                }
                if self.fixed
                else {}
            ),
            "blocks": self.blocks(),
            "kwh": round(self.kwh, 3),
            "need_kwh": round(self.need_kwh, 3),
            "cost": round(self.cost, 2),
            "reachable": self.reachable,
        }


@dataclass(frozen=True, slots=True)
class _Quarter:
    start: datetime
    kw: float
    """What the load may draw in this quarter (0: not available)."""
    hours: float
    """The part of the quarter still ahead."""
    solar_left_kwh: float
    buy: float
    sell: float

    def cost(self, kwh: float) -> float:
        """The solar left over first (it would earn the export price), the rest from the grid."""
        own = min(kwh, self.solar_left_kwh)
        return own * self.sell + (kwh - own) * self.buy

    @property
    def full_kwh(self) -> float:
        return self.kw * self.hours


def room_kw(slot: HorizonSlot, limits: Sequence[GridLimit]) -> float:
    """kW the grid limits leave for the load after the house (spread over the phases like the house)."""
    house_kw = (slot.load_kwh + slot.excluded_kwh) / HOURS
    room = math.inf
    for limit in limits:
        share = limit.house_share if limit.house_share > 0 else 1.0
        room = min(room, limit.kw / share - house_kw)
    return max(room, 0.0)


def _quarters(slots: Sequence[HorizonSlot], req: FlexRequest, limits: Sequence[GridLimit], now: datetime) -> list[_Quarter]:
    begin = max(req.earliest or now, now)
    out: list[_Quarter] = []
    for slot in slots:
        end = slot.start + QUARTER
        if end <= begin or slot.start >= req.deadline:
            continue
        ahead = (min(end, req.deadline) - max(slot.start, begin)).total_seconds() / 3600
        if ahead <= 0:
            continue
        solar_left = max(0.0, slot.solar_kwh - slot.load_kwh - slot.excluded_kwh)
        kw = min(req.max_w / 1000, room_kw(slot, limits))
        if req.source == SOLAR_ONLY:
            kw = min(kw, solar_left / ahead)
        if req.step_w > 0:
            steps = math.floor((kw * 1000 - req.min_w) / req.step_w + 1e-9) if kw * 1000 >= req.min_w else -1
            kw = (req.min_w + steps * req.step_w) / 1000 if steps >= 0 else 0.0
        if kw * 1000 < max(req.min_w, 1.0):
            kw = 0.0
        out.append(_Quarter(slot.start, kw, ahead, solar_left, slot.buy, slot.sell))
    return out


def _windows(quarters: Sequence[_Quarter], length: int) -> list[tuple[float, int]]:
    """(cost per kWh, first index) of every run of ``length`` consecutive usable quarters."""
    out: list[tuple[float, int]] = []
    for i in range(len(quarters) - length + 1):
        run = quarters[i : i + length]
        if any(q.kw <= 0 for q in run) or any(b.start - a.start != QUARTER for a, b in itertools.pairwise(run)):
            continue
        kwh = sum(q.full_kwh for q in run)
        if kwh > 0:
            out.append((sum(q.cost(q.full_kwh) for q in run) / kwh, i))
    return sorted(out)


def place_flexible(
    slots: Sequence[HorizonSlot], req: FlexRequest, limits: Sequence[GridLimit], now: datetime, previous: FlexPlan | None = None
) -> FlexPlan:
    """The cheapest quarters for ``req`` before its deadline.

    Interruptible: the cheapest runs of at least ``min_block_min`` (no start-stop each quarter),
    until the energy is there; the last run only as long and as strong as still needed. Not
    interruptible: one run, the cheapest window that is long enough. What cannot be reached
    before the deadline is planned as far as it goes (``reachable`` false).

    ``previous``: the plan of before. A run of it that has started (the quarter of ``now`` is in
    it) goes on to its end, unless a fresh plan costs at least ``HOLD_SAVING_EUR`` less and
    reaches as much; a run that may not be interrupted always goes on."""
    quarters = _quarters(slots, req, limits, now) if req.energy_kwh > 0 and req.max_w > 0 else []
    fresh = _place(quarters, req, {})
    held_run = _running(previous, quarters, now) if previous is not None else {}
    if not held_run:
        return fresh
    held = _place(quarters, req, held_run)
    if req.interruptible and fresh.cost + HOLD_SAVING_EUR <= held.cost and fresh.kwh >= held.kwh - REACHED_KWH:
        return fresh
    return held


def _running(previous: FlexPlan, quarters: Sequence[_Quarter], now: datetime) -> dict[datetime, float]:
    """The run of ``previous`` that ``now`` is in: from this quarter to its end, at its power
    (as far as the quarter still allows)."""
    here = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
    if here not in previous.quarters:
        return {}
    by_start = {q.start: q for q in quarters}
    out: dict[datetime, float] = {}
    start = here
    while start in previous.quarters and start in by_start:
        q = by_start[start]
        kw = min(previous.kw_of(start), q.kw)
        if kw <= 0:
            break
        out[start] = kw * q.hours
        start += QUARTER
    return out


def _place(quarters: Sequence[_Quarter], req: FlexRequest, fixed: Mapping[datetime, float]) -> FlexPlan:
    plan = FlexPlan(req.load, max(req.energy_kwh, 0.0))
    if not quarters:
        return plan
    need = req.energy_kwh
    by_start = {q.start: q for q in quarters}
    for start, kwh in fixed.items():  # a running run first
        kwh = min(kwh, max(need - plan.kwh, 0.0)) if req.interruptible else kwh
        if kwh > 0:
            plan.put(start, kwh, by_start[start].hours)
            plan.cost += by_start[start].cost(kwh)
    if plan.kwh >= need - REACHED_KWH:
        return plan
    if not req.interruptible:
        if fixed:
            return plan  # the run goes on as it is; no second run
        full = max((q.full_kwh for q in quarters if q.kw > 0), default=0.0)
        length = max(1, math.ceil(need / full - 1e-9)) if full > 0 else 1
        while length > 0:
            windows = _windows(quarters, length)
            if windows:
                _fill(plan, quarters[windows[0][1] : windows[0][1] + length], need, req)
                return plan
            length -= 1  # not that long a window before the deadline: the longest there is
        return plan
    block = max(1, math.ceil(req.min_block_min / 15))
    taken: set[int] = {i for i, q in enumerate(quarters) if q.start in fixed}
    for length in (block, 1):  # with too few long runs left, single quarters for the rest
        for _cost, first in _windows(quarters, length):
            if plan.kwh >= need - REACHED_KWH:
                return plan
            idx = range(first, first + length)
            if any(i in taken for i in idx):
                continue
            taken.update(idx)
            _fill(plan, [quarters[i] for i in idx], need - plan.kwh, req)
    return plan


def _fill(plan: FlexPlan, run: Sequence[_Quarter], need: float, req: FlexRequest) -> None:
    """Put a run in the plan, at full power while needed; the last part lower (not below the
    minimum), or shorter from its most expensive end."""
    full = sum(q.full_kwh for q in run)
    if full <= need:
        for q in run:
            plan.put(q.start, q.full_kwh, q.hours)
            plan.cost += q.cost(q.full_kwh)
        return
    scale = need / full
    if all(q.kw * scale * 1000 >= req.min_w for q in run):
        for q in run:
            kwh = q.full_kwh * scale
            plan.put(q.start, kwh, q.hours)
            plan.cost += q.cost(kwh)
        return
    # Lower power is under the minimum: full power in the cheapest quarters of the run.
    left = need
    for q in sorted(run, key=lambda q: q.cost(q.full_kwh) / q.full_kwh):
        if left <= REACHED_KWH:
            break
        kwh = min(q.full_kwh, max(left, req.min_w / 1000 * q.hours))
        plan.put(q.start, kwh, q.hours)
        plan.cost += q.cost(kwh)
        left -= kwh


def with_flexible(slots: Sequence[HorizonSlot], plan: FlexPlan) -> list[HorizonSlot]:
    """The horizon with the flexible load added as a load the battery does not feed."""
    if not plan.quarters:
        return list(slots)
    return [replace(s, excluded_kwh=s.excluded_kwh + plan.quarters[s.start]) if s.start in plan.quarters else s for s in slots]


def with_battery_rules(slots: Sequence[HorizonSlot], requests: Sequence[FlexRequest]) -> list[HorizonSlot]:
    """Z8b: in the quarters of the fixed blocks of a request with a ``battery`` rule, the planner may
    only do what the rule allows. Several rules on one quarter: the strictest (hold, then the lowest
    limit, then no grid charging)."""
    rules: dict[datetime, tuple[str, float | None]] = {}
    for req in requests:
        if req.battery == BATTERY_FREE or not req.fixed_blocks:
            continue
        for start, end, _ in req.fixed_blocks:
            for s in slots:
                if s.start + QUARTER <= start or s.start >= end:
                    continue
                rules[s.start] = _stricter(rules.get(s.start), (req.battery, req.battery_max_charge_w))
    if not rules:
        return list(slots)
    out = []
    for s in slots:
        rule = rules.get(s.start)
        if rule is None:
            out.append(s)
            continue
        kind, limit_w = rule
        cap = 0.0 if kind in (BATTERY_NO_CHARGE, BATTERY_HOLD) else (limit_w or 0.0) / 1000
        out.append(replace(s, battery_rule=kind, rule_charge_cap_kw=cap))
    return out


_STRICT: Final = {BATTERY_HOLD: 0, BATTERY_NO_CHARGE: 1, BATTERY_LIMIT: 2}


def _stricter(a: tuple[str, float | None] | None, b: tuple[str, float | None]) -> tuple[str, float | None]:
    if a is None:
        return b
    if a[0] == b[0] == BATTERY_LIMIT:
        return (BATTERY_LIMIT, min(a[1] or 0.0, b[1] or 0.0))
    if BATTERY_HOLD in (a[0], b[0]):
        return (BATTERY_HOLD, None)
    if BATTERY_NO_CHARGE in (a[0], b[0]) and BATTERY_LIMIT in (a[0], b[0]):
        # No grid charging is stricter on charging; a limit allows delivering too, as no_charge does.
        return (BATTERY_NO_CHARGE, None)
    return a if _STRICT[a[0]] <= _STRICT[b[0]] else b


def active_charge_cap_w(requests: Sequence[FlexRequest], now: datetime) -> tuple[str, float] | None:
    """Z8b live: the rule of the fixed block running now, as (rule, W the batteries may charge from the
    grid); None without one."""
    rule: tuple[str, float | None] | None = None
    for req in requests:
        if req.battery == BATTERY_FREE:
            continue
        if any(start <= now < end for start, end, _ in req.fixed_blocks):
            rule = _stricter(rule, (req.battery, req.battery_max_charge_w))
    if rule is None:
        return None
    return rule[0], 0.0 if rule[0] in (BATTERY_NO_CHARGE, BATTERY_HOLD) else float(rule[1] or 0.0)


def active_charge_cap_per_set_w(requests: Sequence[FlexRequest], now: datetime) -> float | None:
    """OPDRACHT-suggesties S3 live: the lowest per-set limit of the ``limit`` blocks running now."""
    caps = [
        req.battery_max_charge_w_per_set
        for req in requests
        if req.battery == BATTERY_LIMIT
        and req.battery_max_charge_w_per_set is not None
        and any(start <= now < end for start, end, _ in req.fixed_blocks)
    ]
    return min(caps) if caps else None


def with_breaker(
    slots: Sequence[HorizonSlot],
    plans: Mapping[str, FlexPlan],
    requests: Sequence[FlexRequest],
    consumers: Mapping[str, AircoConfig],
    cap_kw: Callable[[dict[str, float]], float | None],
) -> list[HorizonSlot]:
    """Z8d: in the quarters a load of a consumer on the sets' breaker runs, the sets' grid charging
    is lowered to what the breaker leaves (``cap_kw``: per phase W → kW the sets may charge)."""
    hours = QUARTER.total_seconds() / 3600
    shared: dict[datetime, dict[str, float]] = {}
    for req in requests:
        consumer = consumers.get(req.consumer or "")
        plan = plans.get(req.load)
        if consumer is None or plan is None:
            continue
        for start, kwh in plan.quarters.items():
            per = shared.setdefault(start, {})
            for phase, w in shared_breaker_w(consumer, kwh / hours * 1000, POWER).items():
                per[phase] = per.get(phase, 0.0) + w
    if not shared:
        return list(slots)
    caps: dict[tuple[tuple[str, float], ...], float | None] = {}
    out = []
    for s in slots:
        here = shared.get(s.start)
        if here is None:
            out.append(s)
            continue
        key = tuple(sorted((p, round(w)) for p, w in here.items()))
        if key not in caps:
            caps[key] = cap_kw(here)
        out.append(s if caps[key] is None else replace(s, breaker_charge_cap_kw=caps[key]))
    return out


def fixed_energy(req: FlexRequest, start: datetime, end: datetime) -> float:
    """kWh the fixed blocks of ``req`` hold between ``start`` and ``end``."""
    kwh = 0.0
    for a, b, watts in req.fixed_blocks:
        overlap = (min(b, end) - max(a, start)).total_seconds()
        if overlap > 0:
            kwh += watts / 1000 * overlap / 3600
    return kwh


def grid_conflicts(
    quarters: Mapping[datetime, float],
    slots: Sequence[HorizonSlot],
    limits: Sequence[GridLimit],
    hours: Mapping[datetime, float] | None = None,
) -> list[dict[str, Any]]:
    """Z9: the stretches where a fixed load (kWh per quarter) and the house go over the grid limit
    (main fuse, maximum import, peak target), with the most W over in each; consecutive quarters as one.
    ``hours``: the part of a quarter the load covers, where less than a whole quarter."""
    if not limits:
        return []
    by_start = {s.start: s for s in slots}
    over: list[tuple[datetime, float]] = []
    for start in sorted(quarters):
        slot = by_start.get(start)
        if slot is None:
            continue
        load_kw = quarters[start] / ((hours or {}).get(start) or HOURS)
        room = room_kw(slot, limits)
        if load_kw - room > 0.05:  # more than 50 W over: no rounding noise
            over.append((start, (load_kw - room) * 1000))
    out: list[dict[str, Any]] = []
    for start, watts in over:
        last = out[-1] if out else None
        if last is not None and last["_end"] == start:
            last["_end"] = start + QUARTER
            last["over_w"] = max(last["over_w"], round(watts))
            continue
        out.append({"_start": start, "_end": start + QUARTER, "over_w": round(watts)})
    return [{"start": c["_start"].isoformat(), "end": c["_end"].isoformat(), "kind": "grid_limit", "over_w": c["over_w"]} for c in out]


def place_fixed(slots: Sequence[HorizonSlot], req: FlexRequest, now: datetime, limits: Sequence[GridLimit] = ()) -> FlexPlan:
    """The fixed blocks of ``req`` per quarter of the horizon, from ``now``: not moved, not cut to the
    grid room (the other planner decides; IDEE-evcc-plan-in-zephyr Z8). The cost takes the solar
    left over first, like a flexible load."""
    quarters: dict[datetime, float] = {}
    hours: dict[datetime, float] = {}
    cost = 0.0
    for slot in slots:
        kwh = fixed_energy(req, max(slot.start, now), slot.start + QUARTER)
        if kwh <= 0:
            continue
        quarters[slot.start] = kwh
        if slot.start < now:
            hours[slot.start] = (slot.start + QUARTER - now).total_seconds() / 3600
        solar_left = max(0.0, slot.solar_kwh - slot.load_kwh - slot.excluded_kwh)
        own = min(kwh, solar_left)
        cost += own * slot.sell + (kwh - own) * slot.buy
    need = fixed_energy(req, now, req.deadline)
    conflicts = grid_conflicts(quarters, slots, limits, hours)
    return FlexPlan(
        req.load,
        need,
        quarters,
        cost,
        fixed=True,
        origin=req.origin,
        conflicts=conflicts,
        battery=req.battery,
        battery_max_charge_w=req.battery_max_charge_w,
        battery_max_charge_w_per_set=req.battery_max_charge_w_per_set,
        solar_kwh=solar_used(quarters, slots),
        best=best_for_fixed(slots, req, now, limits),
        hours=hours,
    )


def solar_used(quarters: Mapping[datetime, float], slots: Sequence[HorizonSlot]) -> float:
    """kWh of a load's quarters that the solar left over after the house covers."""
    by_start = {s.start: s for s in slots}
    total = 0.0
    for start, kwh in quarters.items():
        slot = by_start.get(start)
        if slot is not None:
            total += min(kwh, max(0.0, slot.solar_kwh - slot.load_kwh - slot.excluded_kwh))
    return total


def best_for_fixed(slots: Sequence[HorizonSlot], req: FlexRequest, now: datetime, limits: Sequence[GridLimit] = ()) -> FlexPlan | None:
    """Z9: ZEPHYR's own choice for what the fixed blocks still hold: the same kWh, at most the
    highest block power, between ``earliest`` of the request (else now: another planner plans
    while the car is plugged in) and the deadline, within the grid room. None: nothing left, or
    not reachable."""
    ahead = [(max(a, now), b, w) for a, b, w in req.fixed_blocks if b > now and w > 0]
    need = fixed_energy(req, now, req.deadline)
    if not ahead or need <= REACHED_KWH:
        return None
    alt = FlexRequest(
        load=req.load,
        energy_kwh=need,
        deadline=req.deadline,
        max_w=max(w for _, _, w in ahead),
        earliest=req.earliest,
        # One block (a reservation, a charger that cannot pause) is compared with one block of the
        # same length; blocks with gaps (EVCC's slots) with the cheapest quarters.
        interruptible=len(ahead) > 1,
    )
    plan = place_flexible(slots, alt, limits, now)
    if not plan.reachable:
        return None
    plan.solar_kwh = solar_used(plan.quarters, slots)
    return plan


def place_all(
    slots: Sequence[HorizonSlot],
    requests: Sequence[FlexRequest],
    limits: Sequence[GridLimit],
    now: datetime,
    previous: Mapping[str, FlexPlan] | None = None,
) -> tuple[list[HorizonSlot], dict[str, FlexPlan]]:
    """All flexible loads, the earliest deadline first; each sees the room the ones before it left.
    ``previous``: the plans of before, so a run that has started goes on (``place_flexible``)."""
    plans: dict[str, FlexPlan] = {}
    out = list(slots)
    # Fixed blocks first: they do not move, the flexible loads see the room they leave.
    for req in sorted(requests, key=lambda r: (not r.fixed, r.deadline)):
        plan = place_fixed(out, req, now, limits) if req.fixed else place_flexible(out, req, limits, now, (previous or {}).get(req.load))
        plans[req.load] = plan
        out = with_flexible(out, plan)
    return out, plans


def fixed_view(plans: Mapping[str, FlexPlan], names: Mapping[str, str | None], *, fixed: bool = True) -> list[dict[str, Any]]:
    """OPDRACHT-externe-laadblokken-zichtbaar-in-plan §1: every fixed block another planner gave
    (EVCC, ZEPHYR Control, an automation) as the plan counts it, the earliest first. ``name``: the
    consumer it belongs to, else who planned it, else the load's key (never a consumer's id).
    ``unknown``: neither a consumer nor who planned it is known (a plan another integration left
    behind under a key that is no consumer); the panel shows it as an unknown consumer.
    With ``fixed=False``: the loads ZEPHYR placed itself instead (a water heater or heat pump on
    kWh per day, a request without fixed blocks), the same shape."""
    out: list[dict[str, Any]] = []
    for key, plan in plans.items():
        if plan.fixed != fixed or not any(kwh > 0 for kwh in plan.quarters.values()):
            continue
        starts = sorted(plan.quarters)
        out.append(
            {
                "key": key,
                "name": names.get(key) or plan.origin or key,
                "unknown": not names.get(key) and not plan.origin,
                "planned_by": plan.origin,
                "battery": plan.battery,
                "battery_max_charge_w": plan.battery_max_charge_w,
                "battery_max_charge_w_per_set": plan.battery_max_charge_w_per_set,
                "start": starts[0].isoformat(),
                "end": (starts[-1] + QUARTER).isoformat(),
                "kw": round(max(plan.kw_of(start) for start in plan.quarters), 2),
                "kwh": round(plan.kwh, 3),
                "cost": round(plan.cost, 2),
                "blocks": plan.blocks(),
            }
        )
    return sorted(out, key=lambda item: item["start"])


def fixed_per_quarter(plans: Mapping[str, FlexPlan], *, fixed: bool = True) -> dict[datetime, list[dict[str, Any]]]:
    """Per quarter the fixed blocks in it: ``[{key, kw}]`` (§1, for the chart). With
    ``fixed=False``: the loads ZEPHYR placed itself."""
    out: dict[datetime, list[dict[str, Any]]] = {}
    for key, plan in plans.items():
        if plan.fixed != fixed:
            continue
        for start, kwh in plan.quarters.items():
            if kwh > 0:
                out.setdefault(start, []).append({"key": key, "kw": round(plan.kw_of(start), 2)})
    return out


def without_fixed(slots: Sequence[HorizonSlot], plans: Mapping[str, FlexPlan]) -> list[HorizonSlot]:
    """The horizon as it would be without the fixed blocks and their battery rules: to see what
    they changed in the battery plan (§2)."""
    extra: dict[datetime, float] = {}
    for plan in plans.values():
        if plan.fixed:
            for start, kwh in plan.quarters.items():
                extra[start] = extra.get(start, 0.0) + kwh
    out = []
    for s in slots:
        if s.start in extra or s.battery_rule is not None:
            s = replace(s, excluded_kwh=max(s.excluded_kwh - extra.get(s.start, 0.0), 0.0), battery_rule=None, rule_charge_cap_kw=None)
        out.append(s)
    return out


def expired(req: FlexRequest, now: datetime) -> bool:
    return req.deadline <= now - timedelta(minutes=1)


# --- Z8e: release the blocks when the load is done ----------------------------------------------

DREW_W: Final = 500.0
"""Z8e: above this the load really drew (for at least ``DREW_S``)."""
DREW_S: Final = 120.0
DONE_W: Final = 50.0
"""Z8e: below this for at least ``DONE_S``, after it drew in the same block: the load is done."""
DONE_S: Final = 600.0
RESTORES_PER_BLOCK: Final = 1
"""Z8e: drawing again after a release brings the rule back once per block (no flapping)."""


@dataclass(slots=True)
class ReleaseWatch:
    """Z8e per load: what the meter did in the fixed blocks. ``drew`` and ``restores`` are kept
    over a restart (with the block start, ISO); the timers start again (10 min to measure)."""

    drew: set[str] = field(default_factory=set)
    restores: dict[str, int] = field(default_factory=dict)
    above_since: datetime | None = None
    below_since: datetime | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"drew": sorted(self.drew), "restores": dict(self.restores)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ReleaseWatch:
        return cls(
            drew={str(x) for x in data.get("drew") or []}, restores={str(k): int(v) for k, v in (data.get("restores") or {}).items()}
        )

    def step(self, req: FlexRequest, watts: float | None, now: datetime) -> str | None:
        """One meter reading: ``release``, ``restore`` or None. Only inside one of the request's own
        fixed blocks; without a reading the timers stop (no release on missing data)."""
        block = next((a for a, b, _ in req.fixed_blocks if a <= now < b), None)
        if block is None or watts is None:
            self.above_since = self.below_since = None
            return None
        key = block.isoformat()
        if watts > DREW_W:
            self.below_since = None
            self.above_since = self.above_since or now
            if (now - self.above_since).total_seconds() >= DREW_S:
                self.drew.add(key)
                if req.released_at is not None and self.restores.get(key, 0) < RESTORES_PER_BLOCK:
                    self.restores[key] = self.restores.get(key, 0) + 1
                    return "restore"
            return None
        self.above_since = None
        if watts >= DONE_W:
            self.below_since = None
            return None
        self.below_since = self.below_since or now
        if req.released_at is None and key in self.drew and (now - self.below_since).total_seconds() >= DONE_S:
            return "release"
        return None
