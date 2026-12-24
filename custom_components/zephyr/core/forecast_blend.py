"""A combination of the price forecasts (measured only, not yet for the planner).

ZEPHYR measures three forecasts of the market price (jeroen.nl, DynTarNL, EpexPredictor), each with
its own strengths. The blend takes, per quarter, the forecasts of the sources that have one:

* **without their fixed offset:** per source and day ahead the mean error (bias) of its past runs,
  shrunk towards zero while there are few quarters (``SHRINK_QUARTERS``);
* **weighted:** per day ahead from the errors of the sources on the same quarters, with how much
  they move together (their covariance): w ∝ Σ⁻¹·1, never below 0. A source that only repeats what
  another already says (DynTarNL uses EpexPredictor) adds nothing and gets (almost) no weight. The
  covariance is shrunk towards equal, independent errors while there are few quarters, so with
  little history the weights stay near equal. Without shared history: 1 / mean absolute error².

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

Errors = dict[int, dict[str, dict[str, float]]]
"""Per day ahead, per quarter (ISO start of the run day + quarter), the error per source."""


def source_errors(
    runs: Mapping[str, Sequence[Mapping[str, Any]]],
    actual: Callable[[datetime], float | None],
    local_day: Callable[[datetime], date],
    before: str,
) -> Errors:
    """The errors of every source's runs before day ``before``, keyed so that the same quarter
    forecast the same number of days ahead lines up across sources."""
    out: Errors = {}
    for name, source_runs in runs.items():
        for run in source_runs:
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
                out.setdefault(ahead, {}).setdefault(f"{day}/{slot[0]}", {})[name] = float(slot[1]) - real
    return out


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    """Gauss-Jordan for a few sources; None when singular."""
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
                a[r] = [x - f * y for x, y in zip(a[r], a[col], strict=True)]
    return [a[i][n] / a[i][i] for i in range(n)]


def covariance_weights(
    names: Sequence[str], errors: Mapping[str, Mapping[str, float]], biases: Mapping[str, float]
) -> dict[str, float] | None:
    """Weights w ∝ Σ⁻¹·1 from the errors (bias taken off) on the quarters all ``names`` forecast;
    Σ shrunk towards its own diagonal mean on few quarters, then negative weights dropped and the
    rest solved again. None without shared quarters."""
    rows = [[e[n] - biases.get(n, 0.0) for n in names] for e in errors.values() if all(n in e for n in names)]
    if not rows:
        return None
    k = len(names)
    cov = [[sum(r[i] * r[j] for r in rows) / len(rows) for j in range(k)] for i in range(k)]
    prior = max(sum(cov[i][i] for i in range(k)) / k, MIN_ERROR**2)
    share = len(rows) / (len(rows) + SHRINK_QUARTERS)
    shrunk = [[share * cov[i][j] + (1 - share) * (prior if i == j else 0.0) for j in range(k)] for i in range(k)]
    for i in range(k):
        shrunk[i][i] = max(shrunk[i][i], MIN_ERROR**2)
    keep = list(range(k))
    while keep:
        sub = [[shrunk[i][j] for j in keep] for i in keep]
        solved = _solve(sub, [1.0] * len(keep))
        if solved is None:
            return None
        if all(w >= 0 for w in solved):
            total = sum(solved)
            if total <= 0:
                return None
            weights = dict.fromkeys(names, 0.0)
            weights.update({names[i]: w / total for i, w in zip(keep, solved, strict=True)})
            return weights
        keep = [i for i, w in zip(keep, solved, strict=True) if w > 0]
    return None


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


def weights_for(skills: Mapping[str, Skill], ahead: int, errors: Errors | None = None) -> dict[str, tuple[float, float]]:
    """Per source (weight, offset to subtract) for ``ahead``; weights sum to 1. With ``errors``
    the weights come from the covariance (``covariance_weights``), else from 1 / MAE²."""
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
    out = {name: (w / total, offset) for name, (w, offset) in raw.items()}
    if errors is not None and len(skills) > 1:
        at = ahead if ahead in errors else max((a for a in errors if a <= ahead), default=None)
        if at is not None:
            names = sorted(skills)
            # The offsets the blend takes off (shrunk), so the weights see the errors that remain.
            biases = {n: offset for n, (_, offset) in out.items()}
            cov = covariance_weights(names, errors[at], biases)
            if cov is not None:
                out = {name: (cov[name], offset) for name, (_, offset) in out.items()}
    return out


def blend_run(
    day: str,
    made: str,
    runs: Mapping[str, Mapping[str, Any]],
    skills: Mapping[str, Skill],
    local_day: Callable[[datetime], date],
    version: int,
    errors: Errors | None = None,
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
    cache: dict[tuple[int, tuple[str, ...]], dict[str, tuple[float, float]]] = {}
    for start in sorted(per_quarter):
        have = per_quarter[start]
        if len(have) < MIN_SOURCES:
            continue
        ahead = (local_day(datetime.fromisoformat(start)) - run_day).days
        part = cache.get((ahead, tuple(sorted(have))))
        if part is None:
            part = weights_for({n: skills.get(n, {}) for n in have}, ahead, errors)
            cache[(ahead, tuple(sorted(have)))] = part
        market = sum(part[n][0] * (v[0] - part[n][1]) for n, v in have.items())
        low = sum(part[n][0] * (v[1] - part[n][1]) for n, v in have.items())
        high = sum(part[n][0] * (v[2] - part[n][1]) for n, v in have.items())
        slots.append([start, round(market, 6), round(min(low, market), 6), round(max(high, market), 6)])
        weights.setdefault(str(ahead), {n: round(w, 3) for n, (w, _) in sorted(part.items())})
    if not slots:
        return None
    return {"day": day, "made": made, "v": version, "slots": slots, "sources": sorted(runs), "weights": weights}
