"""The house's own use against the outdoor temperature, without a meter of its own
(IDEE-huis-op-buitentemperatuur-zonder-meter).

A heat pump without an energy counter is part of the house use. The house profile is a mean of
the last weeks, so after a mild spell a cold day gets too little. This learns from the house use
per day (without the excluded loads, the appliances and the consumers that have their own line
against the temperature) how much more it uses per degree day:

- **one line for all days**, kWh/day = b(day type) + a_heat × degree days + a_cool × cooling degree
  days: one slope (8–9 weekend days in a month are too few for a line of their own), a base per
  day type (a weekend uses more or less);
- **robust**: least squares, then the days more than 2.5 × the median absolute deviation off are
  removed and the line is fitted again (a party, a day with the oven, a day away);
- **only when it means something**: at least ``MIN_DAYS`` days, the degree days spread over at
  least ``MIN_RANGE_DD`` (cooling: ``MIN_RANGE_CDD``), a positive slope and R² ≥ ``MIN_R2`` (of
  what the day types leave);
- **the shape over the day**: the mean hourly use of the coldest third of the days minus that of
  the mildest third (night setback, a boiler program);
- **correction**: a × (degree days of the day − mean degree days of the days the house profile
  holds: the last ``MEMORY`` days of that day type), bounded.

Pure Python.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from .load_profile import MEMORY, WEEKEND, WORKDAY

OFF: Final = "off"
HEAT: Final = "heat"
COOL: Final = "cool"
HEAT_COOL: Final = "heat_cool"
MODES: Final = (OFF, HEAT, COOL, HEAT_COOL)

MIN_DAYS: Final = 10
MIN_RANGE_DD: Final = 5.0
"""Heating degree days must span at least this much (else the slope is noise)."""
MIN_RANGE_CDD: Final = 2.0
"""Cooling degree days are smaller in a Dutch summer."""
MIN_R2: Final = 0.3
MAD_K: Final = 2.5
MIN_HOURS: Final = 22
"""A day needs this many learned hours (a gap makes a day too low); scaled to 24."""
SHAPE_MIN_DAYS: Final = 3
"""Days in each third before the shape is used (else spread like the house profile)."""
MAX_UP_SHARE: Final = 1.0
MAX_DOWN_SHARE: Final = 0.5
"""The correction is at most +100 % / −50 % of the mean house day (a wrong forecast must not drive the plan)."""


def heats(mode: str) -> bool:
    return mode in (HEAT, HEAT_COOL)


def cools(mode: str) -> bool:
    return mode in (COOL, HEAT_COOL)


@dataclass(frozen=True, slots=True)
class HouseDay:
    day: str
    """Local ISO date."""
    kind: str
    """``workday`` or ``weekend``."""
    dd: float
    cdd: float
    kwh: float
    hours: tuple[float, ...] = ()
    """24 kWh per hour (for the shape); empty: not known."""


@dataclass(frozen=True, slots=True)
class HouseFit:
    heat: float = 0.0
    """kWh per heating degree day (0: not in the line)."""
    cool: float = 0.0
    base: dict[str, float] = field(default_factory=dict)
    """kWh per day at 0 degree days, per day type."""
    r2: float = 0.0
    days: int = 0
    removed: tuple[str, ...] = ()
    dd_range: float = 0.0
    cdd_range: float = 0.0
    active: bool = False
    reason: str | None = "too_few_days"
    """Why not active: ``too_few_days``, ``too_little_spread``, ``no_slope`` or ``weak``."""

    def as_dict(self) -> dict[str, Any]:
        return {
            "kwh_per_degree_day": round(self.heat, 3),
            "kwh_per_cooling_degree_day": round(self.cool, 3),
            "base_kwh": {k: round(v, 3) for k, v in self.base.items()},
            "r2": round(self.r2, 3),
            "days": self.days,
            "needed_days": MIN_DAYS,
            "removed": list(self.removed),
            "dd_range": round(self.dd_range, 2),
            "cdd_range": round(self.cdd_range, 2),
            "active": self.active,
            "reason": self.reason,
        }


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    """Gauss–Jordan with partial pivoting; None when singular."""
    n = len(vector)
    a = [[*row, vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(n):
            if r != col:
                f = a[r][col] / a[col][col]
                for c in range(col, n + 1):
                    a[r][c] -= f * a[col][c]
    return [a[i][n] / a[i][i] for i in range(n)]


def _least_squares(days: Sequence[HouseDay], kinds: Sequence[str], slopes: Sequence[str]) -> dict[str, float] | None:
    """Coefficients: one base per kind in ``kinds`` and a slope per name in ``slopes`` (dd, cdd)."""
    names = [*kinds, *slopes]

    def row(d: HouseDay) -> list[float]:
        return [1.0 if d.kind == k else 0.0 for k in kinds] + [d.dd if s == "dd" else d.cdd for s in slopes]

    rows = [row(d) for d in days]
    n = len(names)
    xtx = [[sum(r[i] * r[j] for r in rows) for j in range(n)] for i in range(n)]
    xty = [sum(r[i] * d.kwh for r, d in zip(rows, days, strict=True)) for i in range(n)]
    solution = _solve(xtx, xty)
    return dict(zip(names, solution, strict=True)) if solution is not None else None


def _predict(coef: Mapping[str, float], d: HouseDay) -> float:
    return coef.get(d.kind, 0.0) + coef.get("dd", 0.0) * d.dd + coef.get("cdd", 0.0) * d.cdd


def fit_house(days: Sequence[HouseDay], mode: str) -> HouseFit:
    """The robust line over ``days`` for ``mode`` (``heat``, ``cool`` or ``heat_cool``)."""
    if mode == OFF or len(days) < MIN_DAYS:
        return HouseFit(days=len(days))
    dd_range = max(d.dd for d in days) - min(d.dd for d in days)
    cdd_range = max(d.cdd for d in days) - min(d.cdd for d in days)
    slopes = [
        s
        for s, wanted, spread, need in (("dd", heats(mode), dd_range, MIN_RANGE_DD), ("cdd", cools(mode), cdd_range, MIN_RANGE_CDD))
        if wanted and spread >= need
    ]
    if not slopes:
        return HouseFit(days=len(days), dd_range=dd_range, cdd_range=cdd_range, reason="too_little_spread")
    kinds = sorted({d.kind for d in days})
    used = list(days)
    removed: list[str] = []
    coef: dict[str, float] | None = None
    for _ in range(2):
        coef = _fit_positive(used, kinds, slopes)
        if coef is None:
            break
        if removed:
            break
        residuals = [d.kwh - _predict(coef, d) for d in used]
        med = statistics.median(residuals)
        mad = statistics.median(abs(r - med) for r in residuals) * 1.4826
        if mad <= 0:
            break
        out = [d for d, r in zip(used, residuals, strict=True) if abs(r - med) > MAD_K * mad]
        if not out or len(used) - len(out) < MIN_DAYS:
            break
        removed = [d.day for d in out]
        used = [d for d in used if d.day not in removed]
    if coef is None or not any(coef.get(s, 0.0) > 0 for s in slopes):
        return HouseFit(days=len(used), removed=tuple(removed), dd_range=dd_range, cdd_range=cdd_range, reason="no_slope")
    r2 = _r2(used, coef, kinds)
    heat, cool = max(coef.get("dd", 0.0), 0.0), max(coef.get("cdd", 0.0), 0.0)
    base = {k: max(coef.get(k, 0.0), 0.0) for k in kinds}
    active = r2 >= MIN_R2
    return HouseFit(heat, cool, base, r2, len(used), tuple(removed), dd_range, cdd_range, active, None if active else "weak")


def _fit_positive(days: Sequence[HouseDay], kinds: Sequence[str], slopes: Sequence[str]) -> dict[str, float] | None:
    """Least squares; a slope that comes out ≤ 0 is left out and the rest fitted again."""
    current = list(slopes)
    while current:
        coef = _least_squares(days, kinds, current)
        if coef is None:
            return None
        bad = [s for s in current if coef[s] <= 0]
        if not bad:
            return coef
        current = [s for s in current if s not in bad]
    return None


def _r2(days: Sequence[HouseDay], coef: Mapping[str, float], kinds: Sequence[str]) -> float:
    """Share of the spread the degree days explain, after the day types' own means."""
    means = {k: statistics.fmean([d.kwh for d in days if d.kind == k]) for k in kinds if any(d.kind == k for d in days)}
    total = sum((d.kwh - means[d.kind]) ** 2 for d in days)
    if total <= 0:
        return 0.0
    rest = sum((d.kwh - _predict(coef, d)) ** 2 for d in days)
    return max(0.0, 1.0 - rest / total)


def shape(days: Sequence[HouseDay], cooling: bool = False) -> list[float] | None:
    """Per hour the extra use of the coldest (hottest) third of the days over the mildest third,
    never below 0; None with too few days or no extra use."""
    known = sorted((d for d in days if len(d.hours) == 24), key=lambda d: d.cdd if cooling else d.dd)
    third = len(known) // 3
    if third < SHAPE_MIN_DAYS:
        return None
    mild, cold = known[:third], known[-third:]
    out = [max(0.0, statistics.fmean(d.hours[h] for d in cold) - statistics.fmean(d.hours[h] for d in mild)) for h in range(24)]
    return [round(v, 4) for v in out] if sum(out) > 0 else None


def baseline(days: Sequence[HouseDay], kind: str) -> tuple[float, float, float] | None:
    """(mean degree days, mean cooling degree days, mean kWh) of the days the house profile holds
    for ``kind``: the newest ``MEMORY`` days of that day type. None without such days."""
    same = sorted((d for d in days if d.kind == kind), key=lambda d: d.day)[-int(MEMORY[kind]) :]
    if not same:
        return None
    return statistics.fmean(d.dd for d in same), statistics.fmean(d.cdd for d in same), statistics.fmean(d.kwh for d in same)


def day_delta(fit: Mapping[str, Any], days: Sequence[HouseDay], kind: str, dd: float, cdd: float) -> float | None:
    """kWh the house uses more (or less) on a day than its profile expects; None without an
    active line or days of that type."""
    if not fit.get("active"):
        return None
    base = baseline(days, kind) or baseline(days, WEEKEND if kind == WORKDAY else WORKDAY)
    if base is None:
        return None
    mean_dd, mean_cdd, mean_kwh = base
    delta = float(fit.get("kwh_per_degree_day") or 0.0) * (dd - mean_dd) + float(fit.get("kwh_per_cooling_degree_day") or 0.0) * (
        cdd - mean_cdd
    )
    return max(-MAX_DOWN_SHARE * mean_kwh, min(delta, MAX_UP_SHARE * mean_kwh))


def days_from(raw: Mapping[str, Sequence[Any]]) -> list[HouseDay]:
    """Stored days (day → [kind, dd, cdd, kWh, hours?]) back to ``HouseDay``."""
    out = []
    for day, v in sorted(raw.items()):
        try:
            hours = tuple(float(x) for x in v[4]) if len(v) > 4 and v[4] else ()
            out.append(HouseDay(day, str(v[0]), float(v[1]), float(v[2]), float(v[3]), hours))
        except (TypeError, ValueError, IndexError):
            continue
    return out
