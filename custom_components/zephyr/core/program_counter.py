"""Runs of an appliance from its energy counter, without a smart plug (28-12).

Some appliances report the energy of the programme that runs (Miele: ``unknown`` between
programmes, 0.0 at the start, then up in steps of 0.1 kWh about every quarter of an hour, back to
``unknown`` at the end). Others have a counter that only goes up. Both give, per programme:

* the start: the counter appears from ``unknown`` (programme counter), or rises after a quiet
  spell (total counter; then one step interval before the first rise);
* the end: the counter goes back to ``unknown``, starts again lower, or rises no more for
  ``QUIET``; then one step interval after the last rise;
* the energy: the last value less the first; the shape per minute from the steps (coarse, but per
  quarter of an hour what the planner needs).

No heating check as with a plug (``judge_run``): steps of 0.1 kWh hide the heating element; only
the kind's minimum energy counts.

Pure Python.
"""

from __future__ import annotations

import itertools
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from .appliances import MIN_KWH, Run

QUIET: Final = timedelta(minutes=30)
"""No rise for this long: the programme ended."""
START_MAX_KWH: Final = 0.15
"""A programme counter starts at (about) 0."""
STEP_DEFAULT: Final = timedelta(minutes=15)
MIN_MINUTES: Final = 10
MIN_RUN_KWH: Final = 0.05
RESET_KWH: Final = 0.05


@dataclass(slots=True)
class _Open:
    start: datetime | None
    """Known (programme counter from ``unknown``) or None: one step before the first rise."""
    base: float
    steps: list[tuple[datetime, float]]


def _interval(steps: Sequence[tuple[datetime, float]], start: datetime | None) -> timedelta:
    times = ([start] if start is not None else []) + [t for t, _ in steps]
    gaps = [(b - a).total_seconds() for a, b in itertools.pairwise(times) if b > a]
    return timedelta(seconds=statistics.median(gaps)) if gaps else STEP_DEFAULT


def _close(run: _Open, end: datetime | None, kind: str) -> Run | None:
    """The run from an open one; ``end`` None: one step interval after the last rise."""
    if not run.steps:
        return None
    step = _interval(run.steps, run.start)
    start = run.start if run.start is not None else run.steps[0][0] - step
    last_at = run.steps[-1][0]
    end = min(end, last_at + step) if end is not None else last_at + step
    end = max(end, last_at)
    minutes = int((end - start).total_seconds() // 60)
    kwh = run.steps[-1][1] - run.base
    if minutes < MIN_MINUTES or kwh < MIN_RUN_KWH:
        return None
    profile = [0.0] * minutes
    at, value = start, run.base
    for t, v in run.steps:
        span = (t - at).total_seconds() / 60
        if span > 0:
            watts = (v - value) * 60_000 / span
            first, last = int((at - start).total_seconds() // 60), int((t - start).total_seconds() // 60)
            for minute in range(max(first, 0), min(max(last, first + 1), minutes)):
                profile[minute] = watts
        at, value = t, v
    minimum = MIN_KWH.get(kind)
    counted = minimum is None or kwh >= minimum
    return Run(start, minutes, round(kwh, 3), tuple(round(w, 1) for w in profile), counted, None if counted else "too_small")


def counter_runs(readings: Sequence[tuple[datetime, float | None]], kind: str, now: datetime) -> tuple[list[Run], datetime | None]:
    """The finished runs in ``readings`` (time, kWh or None for ``unknown``), oldest first, and the
    start of a programme still running at ``now`` (None when none runs)."""
    runs: list[Run] = []
    open_run: _Open | None = None
    prev: float | None = None
    prev_at: datetime | None = None
    quiet_since: datetime | None = None

    def finish(end: datetime | None) -> None:
        nonlocal open_run
        if open_run is not None and (run := _close(open_run, end, kind)) is not None:
            runs.append(run)
        open_run = None

    for at, value in readings:
        if open_run is not None and open_run.steps and at - open_run.steps[-1][0] > QUIET:
            finish(None)
        if value is None:
            if open_run is not None:
                finish(at)
            prev, prev_at = None, at
            continue
        if open_run is None:
            if prev is None and prev_at is not None and value <= START_MAX_KWH:
                open_run = _Open(at, 0.0, [] if value <= 0 else [(at, value)])
            elif prev is not None and value > prev + 1e-6:
                quiet = quiet_since is None or at - quiet_since > QUIET
                open_run = _Open(None if quiet else quiet_since, prev, [(at, value)])
        elif prev is not None and value < prev - RESET_KWH:
            finish(prev_at)
            open_run = _Open(at, 0.0, [] if value <= 0 else [(at, value)]) if value <= START_MAX_KWH else None
        elif prev is None or value > prev + 1e-6:
            open_run.steps.append((at, value))
        if prev is None or value > prev + 1e-6 or value < prev - RESET_KWH:
            quiet_since = at
        prev, prev_at = value, at
    running: datetime | None = None
    if open_run is not None:
        last = open_run.steps[-1][0] if open_run.steps else open_run.start
        if last is not None and now - last > QUIET:
            finish(None)
        else:
            running = open_run.start or (open_run.steps[0][0] - _interval(open_run.steps, None))
    return runs, running
