"""Expensive moments to avoid (OPDRACHT-zephyr-api-avoid, ``zephyr.plan_avoid``).

A load (the air conditioner, driven by ZEPHYR Control) may go off (``off``) or lower
(``lower``) for a while. With a home battery the most expensive market price is not where that
pays: the battery usually delivers then. Only the plan knows where *less use* really saves money
(an empty battery, a charge from the grid that is not needed, more export). So the blocks are
judged with the whole plan (``cost``): less use in the block, the same energy back right after it
(shifting, not saving). A block only counts when it saves at least ``min_saving_eur``.

Limits: ``max_block_min`` at a stretch, ``max_day_min`` per (local) day, ``min_gap_min`` between
two blocks. A block that runs now does not move any more.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, tzinfo
from typing import Any, Final

QUARTER: Final = timedelta(minutes=15)
LOWER_SHARE_PER_C: Final = 0.15
"""``lower``: the part of ``power_w`` one °C less (cooling: more) saves (an estimate)."""
LOWER_SHARE_MAX: Final = 0.6
CANDIDATES: Final = 10
"""Per batch the blocks judged with the whole plan, the best by price first (speed)."""
MAX_JUDGED: Final = 60
"""Per step at most this many blocks judged with the whole plan."""
ACTIONS: Final = ("off", "lower")
SAVES_NOTHING: Final = 0.001
"""€: a block saving no more than this is not one (also with ``min_saving_eur`` 0)."""

CostFn = Callable[[Mapping[datetime, float]], float]
"""€ of the plan with this change in use per quarter (kWh, negative: less)."""


@dataclass(frozen=True, slots=True)
class AvoidRequest:
    """What ``zephyr.plan_avoid`` asks for one load."""

    load: str
    power_w: float
    max_block_min: int = 60
    max_day_min: int = 120
    min_gap_min: int = 30
    min_saving_eur: float = 0.05
    action: str = "off"
    lower_c: float = 2.0
    earliest: datetime | None = None
    deadline: datetime | None = None

    @property
    def share(self) -> float:
        """The part of ``power_w`` the block takes away."""
        if self.action == "lower":
            return min(LOWER_SHARE_MAX, LOWER_SHARE_PER_C * max(0.0, self.lower_c))
        return 1.0

    @property
    def kwh_per_quarter(self) -> float:
        return self.power_w * self.share / 1000 * QUARTER.total_seconds() / 3600

    def as_dict(self) -> dict[str, Any]:
        return {
            "load": self.load,
            "power_w": self.power_w,
            "max_block_min": self.max_block_min,
            "max_day_min": self.max_day_min,
            "min_gap_min": self.min_gap_min,
            "min_saving_eur": self.min_saving_eur,
            "action": self.action,
            "lower_c": self.lower_c,
            "earliest": self.earliest.isoformat() if self.earliest else None,
            "deadline": self.deadline.isoformat() if self.deadline else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AvoidRequest:
        def moment(key: str) -> datetime | None:
            value = data.get(key)
            return datetime.fromisoformat(str(value)) if value else None

        action = str(data.get("action") or "off")
        return cls(
            load=str(data["load"]),
            power_w=float(data["power_w"]),
            max_block_min=int(data.get("max_block_min", 60)),
            max_day_min=int(data.get("max_day_min", 120)),
            min_gap_min=int(data.get("min_gap_min", 30)),
            min_saving_eur=float(data.get("min_saving_eur", 0.05)),
            action=action if action in ACTIONS else "off",
            lower_c=float(data.get("lower_c", 2.0)),
            earliest=moment("earliest"),
            deadline=moment("deadline"),
        )


@dataclass(slots=True)
class AvoidBlock:
    start: datetime
    end: datetime
    saving_eur: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat(), "saving_eur": round(self.saving_eur, 2)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AvoidBlock:
        return cls(
            datetime.fromisoformat(str(data["start"])), datetime.fromisoformat(str(data["end"])), float(data.get("saving_eur") or 0.0)
        )


@dataclass(slots=True)
class AvoidPlan:
    load: str
    blocks: list[AvoidBlock] = field(default_factory=list)
    saving_eur: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "load": self.load,
            "blocks": [b.as_dict() for b in self.blocks],
            "saving_eur": None if self.saving_eur is None else round(self.saving_eur, 2),
        }

    def key(self) -> tuple[tuple[datetime, datetime], ...]:
        return tuple((b.start, b.end) for b in self.blocks)


def shift_of(
    blocks: Sequence[tuple[datetime, datetime]], kwh: float, available: Mapping[datetime, float] | None = None
) -> dict[datetime, float]:
    """Use per quarter: ``kwh`` less in each block quarter, the same back in as many quarters
    right after the block (they may overlap another block's rebound: that adds up). With
    ``available`` (the use the horizon has per quarter) no more goes than is there, and only that
    comes back: the shift never adds energy."""
    out: dict[datetime, float] = {}
    for start, end in blocks:
        quarters = int((end - start) / QUARTER)
        for i in range(quarters):
            q = start + i * QUARTER
            less = kwh if available is None else max(0.0, min(kwh, available.get(q, 0.0) + out.get(q, 0.0)))
            out[q] = out.get(q, 0.0) - less
            back = end + i * QUARTER
            out[back] = out.get(back, 0.0) + less
    return out


def _local_day(moment: datetime, tz: tzinfo) -> Any:
    return moment.astimezone(tz).date()


def _fits(start: datetime, end: datetime, chosen: Sequence[tuple[datetime, datetime]], req: AvoidRequest, tz: tzinfo) -> bool:
    """Within the limits next to the blocks already chosen: no overlap, ``min_gap_min`` apart,
    not longer at a stretch than ``max_block_min``, and the day's total within ``max_day_min``."""
    gap = timedelta(minutes=req.min_gap_min)
    if end - start > timedelta(minutes=req.max_block_min):
        return False
    for other_start, other_end in chosen:
        if start < other_end + gap and other_start < end + gap:
            return False
    used: dict[Any, float] = {}
    for a, b in [*chosen, (start, end)]:
        q = a
        while q < b:
            day = _local_day(q, tz)
            used[day] = used.get(day, 0.0) + 15
            q += QUARTER
    return all(minutes <= req.max_day_min for minutes in used.values())


def place_avoid(
    starts: Sequence[datetime],
    buy: Mapping[datetime, float],
    req: AvoidRequest,
    now: datetime,
    cost: CostFn,
    tz: tzinfo,
    locked: Sequence[AvoidBlock] = (),
    beyond_buy: float = 0.0,
    available: Mapping[datetime, float] | None = None,
) -> AvoidPlan:
    """The blocks for ``req`` in the quarters ``starts`` (known prices), greedy: each step the block
    that saves most with the whole plan, as long as it saves at least ``min_saving_eur``.
    ``locked``: blocks that run now (kept, counted first). ``buy``: € per kWh per quarter, to pick
    the candidates worth judging (a quarter after the horizon: ``beyond_buy``)."""
    kwh = req.kwh_per_quarter
    chosen: list[AvoidBlock] = [replace(b) for b in locked]
    if kwh <= 0 or not starts:
        return AvoidPlan(req.load, chosen, 0.0 if not chosen else None)
    allowed = [
        q
        for q in starts
        if q >= now and (req.earliest is None or q >= req.earliest) and (req.deadline is None or q + QUARTER <= req.deadline)
    ]
    longest = max(1, req.max_block_min // 15)
    base = cost(shift_of([(b.start, b.end) for b in chosen], kwh, available))
    start_cost = cost({}) if chosen else base
    current = base

    def proxy(start: datetime, length: int) -> float:
        def less(q: datetime) -> float:
            return kwh if available is None else min(kwh, available.get(q, 0.0))

        return sum(
            less(start + i * QUARTER) * (buy.get(start + i * QUARTER, 0.0) - buy.get(start + (length + i) * QUARTER, beyond_buy))
            for i in range(length)
        )

    allowed_set = set(allowed)
    while True:
        spans = [(b.start, b.end) for b in chosen]
        options: list[tuple[float, datetime, int]] = []
        for start in allowed:
            for length in range(1, longest + 1):
                end = start + length * QUARTER
                if end - QUARTER not in allowed_set:
                    break
                if _fits(start, end, spans, req, tz):
                    options.append((proxy(start, length), start, length))
        if not options:
            break
        options.sort(key=lambda o: -o[0])
        best: tuple[float, datetime, int] | None = None
        # The price alone does not know where the battery delivers anyway: judge the best by price
        # first, and the next ones while none of those pays (up to ``MAX_JUDGED``).
        for first in range(0, min(len(options), MAX_JUDGED), CANDIDATES):
            for _score, start, length in options[first : first + CANDIDATES]:
                value = cost(shift_of([*spans, (start, start + length * QUARTER)], kwh, available))
                if best is None or value < best[0]:
                    best = (value, start, length)
            assert best is not None
            if current - best[0] >= max(req.min_saving_eur, SAVES_NOTHING):
                break
        assert best is not None
        saving = current - best[0]
        if saving < req.min_saving_eur or saving <= SAVES_NOTHING:
            break  # a block that saves nothing is no reason to switch the device off
        chosen.append(AvoidBlock(best[1], best[1] + best[2] * QUARTER, saving))
        current = best[0]
    chosen.sort(key=lambda b: b.start)
    return AvoidPlan(req.load, chosen, start_cost - current)


def with_avoid(slots: Sequence[Any], delta: Mapping[datetime, float], excluded: bool) -> list[Any]:
    """The horizon with the shift: in the excluded load (a load the battery does not feed) when
    ``excluded``, else in the house use; never below zero."""
    if not delta:
        return list(slots)
    out = []
    for slot in slots:
        kwh = delta.get(slot.start, 0.0)
        if kwh:
            if excluded:
                slot = replace(slot, excluded_kwh=max(0.0, slot.excluded_kwh + kwh))
            else:
                slot = replace(slot, load_kwh=max(0.0, slot.load_kwh + kwh))
        out.append(slot)
    return out


def expired(req: AvoidRequest, now: datetime) -> bool:
    return req.deadline is not None and req.deadline <= now
