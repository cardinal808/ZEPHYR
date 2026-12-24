"""A combination of the price forecasts (measured only, not yet for the planner).

ZEPHYR measures three forecasts of the market price (jeroen.nl, DynTarNL, EpexPredictor), each with
its own strengths. The blend takes, per quarter, the forecasts of the sources that have one:

* **without their fixed offset:** per source and day ahead the mean error (bias) of its past runs,
  shrunk towards zero while there are few quarters (``SHRINK_QUARTERS``);
* **weighted:** per source and day ahead by 1 / mean absolute error², the error also shrunk towards
  the sources' mean, so with little history the weights stay near equal.

Only runs of earlier days count, so a blend is a fair forecast, made with what was known that
morning. The band (low/high) is blended the same way, each shifted by the source's offset.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime
from typing import Any, Final

MIN_SOURCES: Final = 2
"""A quarter is blended only when at least this many sources forecast it."""
SHRINK_QUARTERS: Final = 200
"""Quarters of history (about two days) at which a source's own figures weigh as much as the prior."""
DEFAULT_ERROR: Final = 0.05
"""€/kWh: the mean absolute error assumed before anything is measured (equal weights)."""
MIN_ERROR: Final = 0.005
"""€/kWh: a floor, so one lucky source does not take all the weight."""


Skill = dict[int, tuple[float, float, int]]
"""Per day ahead: (mean absolute error, bias, quarters)."""


def source_skill(
    runs: Sequence[Mapping[str, Any]],
    actual: Callable[[datetime], float | None],
    local_day: Callable[[datetime], date],
    before: str,
) -> Skill:
    """Mean absolute error and bias per day ahead of a source's runs made before day ``before``."""
    sums: dict[int, list[float]] = {}
    for run in runs:
        day = str(run.get("day", ""))
        if not day or day >= before:
            continue
        run_day = date.fromisoformat(day)
        for slot in run.get("slots", []):
            moment = datetime.fromisoformat(slot[0])
            real = actual(moment)
            if real is None:
                continue
            ahead = (local_day(moment) - run_day).days
            item = sums.setdefault(ahead, [0.0, 0.0, 0])
            error = float(slot[1]) - real
            item[0] += abs(error)
            item[1] += error
            item[2] += 1
    return {ahead: (s[0] / s[2], s[1] / s[2], int(s[2])) for ahead, s in sums.items() if s[2]}


def _at(skill: Skill, ahead: int) -> tuple[float, float, int] | None:
    """The figures for ``ahead``; beyond what was measured, those of the farthest measured day."""
    if ahead in skill:
        return skill[ahead]
    known = [a for a in skill if a <= ahead]
    return skill[max(known)] if known else None


def weights_for(skills: Mapping[str, Skill], ahead: int) -> dict[str, tuple[float, float]]:
    """Per source (weight, offset to subtract) for ``ahead``; weights sum to 1."""
    figures = {name: _at(skill, ahead) for name, skill in skills.items()}
    measured = [f[0] for f in figures.values() if f is not None]
    prior = sum(measured) / len(measured) if measured else DEFAULT_ERROR
    raw: dict[str, tuple[float, float]] = {}
    for name, f in figures.items():
        if f is None:
            raw[name] = (1 / max(prior, MIN_ERROR) ** 2, 0.0)
            continue
        mae, bias, n = f
        share = n / (n + SHRINK_QUARTERS)
        error = max(share * mae + (1 - share) * prior, MIN_ERROR)
        raw[name] = (1 / error**2, share * bias)
    total = sum(w for w, _ in raw.values()) or 1.0
    return {name: (w / total, offset) for name, (w, offset) in raw.items()}


def blend_run(
    day: str,
    made: str,
    runs: Mapping[str, Mapping[str, Any]],
    skills: Mapping[str, Skill],
    local_day: Callable[[datetime], date],
    version: int,
) -> dict[str, Any] | None:
    """The blend of the sources' runs of ``day`` (one run per source), in the same shape as a run:
    ``slots`` of ``[start, market, low, high]``. None when fewer than ``MIN_SOURCES`` sources
    forecast any quarter. ``weights``: per day ahead the weight per source (no prices)."""
    per_quarter: dict[str, dict[str, tuple[float, float, float]]] = {}
    for name, run in runs.items():
        for slot in run.get("slots", []):
            per_quarter.setdefault(slot[0], {})[name] = (float(slot[1]), float(slot[2]), float(slot[3]))
    run_day = date.fromisoformat(day)
    slots: list[list[Any]] = []
    weights: dict[str, dict[str, float]] = {}
    for start in sorted(per_quarter):
        have = per_quarter[start]
        if len(have) < MIN_SOURCES:
            continue
        ahead = (local_day(datetime.fromisoformat(start)) - run_day).days
        part = weights_for({n: skills.get(n, {}) for n in have}, ahead)
        market = sum(part[n][0] * (v[0] - part[n][1]) for n, v in have.items())
        low = sum(part[n][0] * (v[1] - part[n][1]) for n, v in have.items())
        high = sum(part[n][0] * (v[2] - part[n][1]) for n, v in have.items())
        slots.append([start, round(market, 6), round(min(low, market), 6), round(max(high, market), 6)])
        weights.setdefault(str(ahead), {n: round(w, 3) for n, (w, _) in sorted(part.items())})
    if not slots:
        return None
    return {"day": day, "made": made, "v": version, "slots": slots, "sources": sorted(runs), "weights": weights}
