"""The charge and deliver curves of the sets together (27-12): how fast they can charge and
deliver at each filling.

The planner sees the sets as one battery. With one charge power to 100 % it planned too short a
block when the sets differ: a set of 2400 W is full long before one of 1200 W, after which only the
slow set charges, and every set takes less near full (the cells' last part: AC2 went from 1200 W to
170 W at 98–99 %). So the curve: from the sets' state now, each charging at its own maximum, a full
set dropping out, and above ``TAPER_FROM`` % each set's power running down to ``TAPER_END`` of its
maximum at 100 %. As ``(energy above the floor kWh, kW)`` points, in the planner's energy (the sum
of each set's energy within its own limits). Below the energy now every set has room: their sum.

Delivering (27-12, evening): the same the other way. Fast sets reach their own minimum first,
after which only the slow ones deliver (two sets of 1.8 kW empty at 19:45, two of 1.2 kW still
at 47 %): from the state now each set at its own maximum, an empty set dropping out. Above the
energy now every set has energy: their sum. No taper near the minimum (none seen).

Pure Python.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

TAPER_FROM: Final = 95.0
"""% from which a set takes less (the cells' last part)."""
TAPER_END: Final = 0.15
"""Share of its maximum a set still takes at 100 % (seen: 1200 W → 170 W)."""
STEP_H: Final = 1 / 60
"""The simulation's step: one minute."""
MAX_POINTS: Final = 40


@dataclass(frozen=True, slots=True)
class CurveSet:
    capacity_kwh: float
    soc: float
    min_soc: float
    max_soc: float
    charge_kw: float
    deliver_kw: float = 0.0


def taper(soc: float) -> float:
    """Share of a set's maximum it takes at ``soc`` %."""
    if soc <= TAPER_FROM:
        return 1.0
    return max(TAPER_END, 1.0 - (1.0 - TAPER_END) * (soc - TAPER_FROM) / (100.0 - TAPER_FROM))


def charge_curve(sets: Sequence[CurveSet], eta_in: float = 0.93) -> tuple[tuple[float, float], ...]:
    """``(energy kWh, kW)`` points from the energy now to full (see the module); empty for one set
    without a taper, or without sets (the planner then uses its one charge power)."""
    sets = [s for s in sets if s.capacity_kwh > 0 and s.max_soc > s.min_soc and s.charge_kw > 0]
    if not sets:
        return ()
    soc = [min(max(s.soc, s.min_soc), s.max_soc) for s in sets]

    def energy() -> float:
        return sum((x - s.min_soc) / 100 * s.capacity_kwh for s, x in zip(sets, soc, strict=True))

    def power() -> float:
        return sum(s.charge_kw * taper(x) for s, x in zip(sets, soc, strict=True) if x < s.max_soc - 1e-6)

    full_kw = sum(s.charge_kw for s in sets)
    points: list[tuple[float, float]] = [(0.0, full_kw)]
    start = energy()
    if start > 0:
        points.append((round(start, 3), round(full_kw, 3)))
    samples: list[tuple[float, float]] = [(start, power())]
    for _ in range(int(48 / STEP_H)):  # never more than two days of charging
        if power() <= 0:
            break
        for i, s in enumerate(sets):
            if soc[i] >= s.max_soc - 1e-6:
                continue
            kwh = s.charge_kw * taper(soc[i]) * STEP_H * eta_in
            soc[i] = min(s.max_soc, soc[i] + kwh / s.capacity_kwh * 100)
        samples.append((energy(), power()))
    if all(abs(kw - full_kw) < 1e-6 for _, kw in samples[:-1]):
        return ()  # the one charge power holds all the way: no curve needed
    every = max(1, len(samples) // MAX_POINTS)
    for e, kw in samples[1::every]:
        points.append((round(e, 3), round(kw, 3)))
    end_e = samples[-1][0]
    if points[-1][0] < end_e:
        points.append((round(end_e, 3), 0.0))
    # Keep the points rising in energy (a first sample at the start may repeat it).
    out: list[tuple[float, float]] = []
    for e, kw in points:
        if out and e <= out[-1][0]:
            out[-1] = (out[-1][0], min(out[-1][1], kw))
            continue
        out.append((e, kw))
    return tuple(out)


def deliver_curve(sets: Sequence[CurveSet], eta_out: float = 0.93) -> tuple[tuple[float, float], ...]:
    """``(energy kWh, kW)`` points from empty to the energy now (see the module), rising in energy;
    empty when the one deliver power holds all the way down (one set, or sets that empty together)."""
    sets = [s for s in sets if s.capacity_kwh > 0 and s.max_soc > s.min_soc and s.deliver_kw > 0]
    if not sets:
        return ()
    soc = [min(max(s.soc, s.min_soc), s.max_soc) for s in sets]

    def energy() -> float:
        return sum((x - s.min_soc) / 100 * s.capacity_kwh for s, x in zip(sets, soc, strict=True))

    def power() -> float:
        return sum(s.deliver_kw for s, x in zip(sets, soc, strict=True) if x > s.min_soc + 1e-6)

    full_kw = sum(s.deliver_kw for s in sets)
    samples: list[tuple[float, float]] = [(energy(), power())]
    for _ in range(int(48 / STEP_H)):
        if power() <= 0:
            break
        for i, s in enumerate(sets):
            if soc[i] <= s.min_soc + 1e-6:
                continue
            kwh = s.deliver_kw * STEP_H / eta_out
            soc[i] = max(s.min_soc, soc[i] - kwh / s.capacity_kwh * 100)
        samples.append((energy(), power()))
    if all(abs(kw - full_kw) < 1e-6 for _, kw in samples[:-1]):
        return ()  # the one deliver power holds until empty: no curve needed
    every = max(1, len(samples) // MAX_POINTS)
    picked = [samples[0], *samples[every:-1:every], samples[-1]]
    # A set that drops out: keep the step sharp (the point just before it).
    for i in range(1, len(samples)):
        if samples[i][1] < samples[i - 1][1] - 1e-6:
            picked.extend((samples[i - 1], samples[i]))
    out: list[tuple[float, float]] = []
    for e, kw in sorted({(round(e, 3), round(kw, 3)) for e, kw in picked}):
        if out and e <= out[-1][0]:
            out[-1] = (out[-1][0], max(out[-1][1], kw))
            continue
        out.append((e, kw))
    if out[-1][1] < full_kw:  # above the energy now: every set has energy
        out.append((round(out[-1][0] + 1e-3, 3), round(full_kw, 3)))
    return tuple(out)


def kw_at(curve: Sequence[tuple[float, float]], energy: float) -> float | None:
    """The curve's kW at ``energy`` (linear between points); None without a curve."""
    if not curve:
        return None
    if energy <= curve[0][0]:
        return curve[0][1]
    for (e0, k0), (e1, k1) in itertools.pairwise(curve):
        if energy <= e1:
            return k0 if e1 <= e0 else k0 + (k1 - k0) * (energy - e0) / (e1 - e0)
    return curve[-1][1]


@lru_cache(maxsize=8192)
def slot_kw(
    curve: tuple[tuple[float, float], ...], charge_kw: float, eta_in: float, capacity_kwh: float, energy: float, hours: float
) -> float:
    """The charge power in a slot from ``energy``: the curve's mean over the slot, at most
    ``charge_kw`` (cached: the planner asks the same grid points many times)."""
    first = kw_at(curve, energy)
    if first is None:
        return charge_kw
    after = kw_at(curve, min(energy + first * hours * eta_in, capacity_kwh))
    return min(charge_kw, (first + (after if after is not None else first)) / 2)


@lru_cache(maxsize=8192)
def slot_deliver_kw(curve: tuple[tuple[float, float], ...], deliver_kw: float, eta_out: float, energy: float, hours: float) -> float:
    """The deliver power in a slot from ``energy``: the curve's mean over the slot, at most
    ``deliver_kw``."""
    first = kw_at(curve, energy)
    if first is None:
        return deliver_kw
    after = kw_at(curve, max(energy - first * hours / eta_out, 0.0))
    return min(deliver_kw, (first + (after if after is not None else first)) / 2)
