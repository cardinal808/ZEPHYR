"""Rebuild the counter values of one day in the cost log (OPDRACHT-teller-dag-corrigeren §2).

``statistics``: the quarters from the long-term statistics of Home Assistant (5-minute rows,
else the hour spread over its quarters by a shape). ``estimate`` (solar only): the same quarter
of the days around it. A quarter above the counter's cap is a jump: the mean of its neighbours.
Pure functions; the recorder fetches the rows and evaluates the day again.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any, Final

QUARTER: Final = timedelta(minutes=15)
FIVE_MIN_ROWS: Final = 3
"""Rows of 5 minutes a counter needs for a whole quarter."""
ESTIMATE_DAYS: Final = 7
"""Days before and after the repaired day whose same quarter feeds an estimate."""

Rows = Mapping[str, Sequence[tuple[datetime, float]]]
"""Per entity: (start UTC, change in kWh) of the statistics rows."""


def _floor(moment: datetime, minutes: int) -> datetime:
    return moment.replace(minute=moment.minute - moment.minute % minutes, second=0, microsecond=0)


def quarters_from_statistics(
    five_min: Rows, hourly: Rows, starts: Iterable[datetime], shape: Mapping[datetime, float]
) -> dict[datetime, float]:
    """kWh per quarter start (of ``starts``) summed over the entities.

    A quarter takes its 5-minute rows when every entity has a whole quarter of them; else its
    hour, spread over the hour's quarters of ``starts`` by ``shape`` (weights, evenly when they
    are all 0). A quarter without either is left out.
    """
    wanted = sorted(set(starts))
    entities = sorted({*five_min, *hourly})
    sums: dict[datetime, float] = {}
    counts: dict[datetime, dict[str, int]] = {}
    for entity, rows in five_min.items():
        for begin, change in rows:
            quarter = _floor(begin, 15)
            sums[quarter] = sums.get(quarter, 0.0) + max(change, 0.0)
            box = counts.setdefault(quarter, {})
            box[entity] = box.get(entity, 0) + 1
    out: dict[datetime, float] = {
        q: round(sums[q], 4) for q in wanted if q in counts and all(counts[q].get(e, 0) >= FIVE_MIN_ROWS for e in five_min) and five_min
    }
    per_hour: dict[datetime, float] = {}
    seen: dict[datetime, set[str]] = {}
    for entity, rows in hourly.items():
        for begin, change in rows:
            hour = _floor(begin, 60)
            per_hour[hour] = per_hour.get(hour, 0.0) + max(change, 0.0)
            seen.setdefault(hour, set()).add(entity)
    missing = [q for q in wanted if q not in out]
    by_hour: dict[datetime, list[datetime]] = {}
    for quarter in missing:
        by_hour.setdefault(_floor(quarter, 60), []).append(quarter)
    for hour, quarters in by_hour.items():
        if hour not in per_hour or seen.get(hour) != set(hourly) or not entities:
            continue
        # The quarters of this hour that already have 5-minute rows keep them; the rest share what is left.
        known = sum(out.get(hour + QUARTER * i, 0.0) for i in range(4) if hour + QUARTER * i in out)
        left = max(per_hour[hour] - known, 0.0)
        weights = [max(shape.get(q, 0.0), 0.0) for q in quarters]
        total = sum(weights)
        for quarter, weight in zip(quarters, weights, strict=True):
            share = weight / total if total > 0 else 1 / len(quarters)
            out[quarter] = round(left * share, 4)
    return out


def remove_jumps(values: Mapping[datetime, float], cap: float) -> tuple[dict[datetime, float], int]:
    """Quarters above ``cap`` get the mean of their nearest neighbours under it (0 without them)."""
    order = sorted(values)
    out = dict(values)
    jumps = 0
    for index, quarter in enumerate(order):
        if values[quarter] <= cap:
            continue
        jumps += 1
        around = [
            values[order[j]]
            for j in (index - 1, index + 1)
            if 0 <= j < len(order) and values[order[j]] <= cap and abs(order[j] - quarter) == QUARTER
        ]
        out[quarter] = round(sum(around) / len(around), 4) if around else 0.0
    return out, jumps


def estimate_quarters(
    history: Mapping[datetime, float], starts: Iterable[datetime], daylight: Mapping[datetime, bool], cap: float
) -> dict[datetime, float]:
    """Per quarter: the mean of the same quarter on up to ``ESTIMATE_DAYS`` days before and after
    (values above ``cap`` left out); 0 at night and without any such day."""
    out: dict[datetime, float] = {}
    for quarter in starts:
        if not daylight.get(quarter, True):
            out[quarter] = 0.0
            continue
        same = [
            history[moment]
            for d in range(1, ESTIMATE_DAYS + 1)
            for moment in (quarter - timedelta(days=d), quarter + timedelta(days=d))
            if moment in history and 0.0 <= history[moment] <= cap
        ]
        out[quarter] = round(sum(same) / len(same), 4) if same else 0.0
    return out


def hourly_totals(values: Mapping[datetime, float], to_local: Any) -> dict[int, float]:
    """kWh per local hour (0–23) of quarter values; ``to_local`` turns a UTC moment into local time."""
    out: dict[int, float] = {}
    for quarter, kwh in values.items():
        hour = to_local(quarter).hour
        out[hour] = round(out.get(hour, 0.0) + kwh, 4)
    return out
