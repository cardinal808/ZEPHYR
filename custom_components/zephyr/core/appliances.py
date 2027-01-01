"""Planned appliances: dishwasher, washing machine, dryer (B36, SPEC-geplande-verbruikers).

The user announces a run; the planner counts its energy profile in the expected use and
advises the cheapest start within the window, judged on the whole plan (battery, solar,
prices), not just the price at that moment.

This module is pure: profiles (default per kind or learned from a smart plug), detecting
runs in a power series, spreading a run over quarters and finding the best start.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any, Final

QUARTER: Final = timedelta(minutes=15)

DISHWASHER: Final = "dishwasher"
WASHER: Final = "washer"
DRYER_HEAT_PUMP: Final = "dryer_heat_pump"
DRYER_CONDENSER: Final = "dryer_condenser"
OTHER: Final = "other"
KINDS: Final = (DISHWASHER, WASHER, DRYER_HEAT_PUMP, DRYER_CONDENSER, OTHER)
DRYERS: Final = (DRYER_HEAT_PUMP, DRYER_CONDENSER)

HEATING_W: Final = 1000.0
"""A heating element: a run of a dishwasher, washing machine or condenser dryer has one (OPDRACHT-zonneladen-airco-relais-apparaten §4)."""
HEATING_MINUTES: Final = 3
MIN_KWH: Final = {DISHWASHER: 0.3, WASHER: 0.15, DRYER_CONDENSER: 0.8, DRYER_HEAT_PUMP: 0.3}
"""Below this a run is not one of this kind (a tap keeping water hot, a short programme of nothing)."""
NEEDS_HEATING: Final = (DISHWASHER, WASHER, DRYER_CONDENSER)
"""A heat-pump dryer may stay below 1 000 W: for it only the minimum energy counts."""
BASE_PERCENTILE: Final = 0.10
BASE_MARGIN_W: Final = 5.0
BASE_MIN_HOURS: Final = 6.0
"""Below this much history the base is not known (a run alone would look like the base)."""
BASE_MAX_W: Final = 50.0
"""A standby above this is not a standby: the base stays 0 (the old threshold of 5 W)."""

RUN_ON_W: Final = {DISHWASHER: 25.0, WASHER: 25.0, DRYER_CONDENSER: 25.0, DRYER_HEAT_PUMP: 25.0}
"""A run of these kinds draws more than this (OPDRACHT-apparaat-uitgestelde-start): a washing
machine waiting for a delayed start draws 5–8 W (display, clock), above base + 5 W. *Other*
keeps base + 5 W."""
OFF_MINUTES: Final = {DISHWASHER: 60.0}
"""How long a run stays below the threshold before it ended (default 5 min). A dishwasher dries
for 40 minutes and more below 25 W after its last heating: with 5 min a run ended halfway, was
split in two (83 + 27 min) and planned again while it was still drying."""


PULSE_MINUTES: Final = 5.0
"""During a long pause, an on-period shorter than this is a pulse of something else on the plug."""


def off_minutes_for(kind: str | None) -> float:
    return OFF_MINUTES.get(kind or "", 5.0)


CONFIRM_S: Final = 60.0
"""Above the threshold this long (or once at ``HEATING_W``) before an appliance counts as running."""
WAIT_MIN_W: Final = 2.0
WAIT_MIN_S: Final = 600.0
"""2 W up to the threshold for 10 minutes with a run planned: waiting for a delayed start."""


def run_threshold(kind: str | None, base_w: float = 0.0) -> float:
    """The power above which a plug is in a run: base + 5 W, at least 5 W, and per kind at least
    ``RUN_ON_W`` (a waiting display is no run)."""
    return max(BASE_MARGIN_W, base_w + BASE_MARGIN_W, RUN_ON_W.get(kind or "", 0.0))


MIN_RUNS: Final = 3
"""Runs needed before the learned profile replaces the default one."""
RUNS_KEPT: Final = 20
CHEAPER_BY: Final = 0.02
"""A later start must save at least this much (€) over the earliest good one (ease of use)."""
TIE: Final = 0.005
"""Starts within this much (€) of the cheapest count as equally cheap: the earliest of them wins."""


def _segments(*parts: tuple[int, float]) -> list[float]:
    """Profile per minute from (minutes, W) parts."""
    out: list[float] = []
    for minutes, watts in parts:
        out.extend([watts] * minutes)
    return out


def default_profile(kind: str) -> list[float]:
    """First estimate per minute (W) per kind (SPEC-geplande-verbruikers §3.1)."""
    if kind == DISHWASHER:  # 1.0 kWh, 2:30: heating at the start and drying at the end
        return _segments((15, 2000.0), (105, 50.0), (15, 1700.0), (15, 50.0))
    if kind == WASHER:  # 0.8 kWh, 2:00: heating the first 15 min, then washing, spinning
        return _segments((15, 2000.0), (90, 130.0), (15, 400.0))
    if kind == DRYER_HEAT_PUMP:  # 1.2 kWh, 2:30
        return _segments((150, 480.0))
    if kind == DRYER_CONDENSER:  # 2.5 kWh, 1:45
        return _segments((105, 1430.0))
    return _segments((60, 1000.0))


def filled_profile(kind: str, kwh: float | None, minutes: int | None) -> list[float] | None:
    """IDEE-apparaat-zonder-vermogenssensor: the shape of the kind's profile, stretched to ``minutes``
    and scaled to ``kwh``. None when neither is filled in; one of them alone keeps the other from
    the kind's profile."""
    if not kwh and not minutes:
        return None
    base = default_profile(kind)
    length = max(int(minutes or len(base)), 1)
    shape = [base[min(int(i * len(base) / length), len(base) - 1)] for i in range(length)]
    target = float(kwh) if kwh else profile_kwh(base)
    have = profile_kwh(shape)
    return [w * target / have for w in shape] if have > 0 else shape


def profile_kwh(profile: Sequence[float]) -> float:
    return sum(profile) / 60 / 1000


@dataclass(frozen=True, slots=True)
class Run:
    """A run seen on a smart plug."""

    start: datetime
    minutes: int
    kwh: float
    profile: tuple[float, ...]
    """Mean power per minute (W)."""
    counted: bool = True
    """False: seen on the plug, but not a run of this kind (``reason``); left out of the profile."""
    reason: str | None = None
    """Why not counted: ``too_small`` (energy below the kind's minimum) or ``no_heating``."""
    merged: int = 0
    """Overlapping runs merged into this one (OPDRACHT-herstart-standby §4)."""

    @property
    def end(self) -> datetime:
        return self.start + timedelta(minutes=self.minutes)

    @property
    def peak_w(self) -> float:
        return max(self.profile, default=0.0)

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "minutes": self.minutes,
            "kwh": round(self.kwh, 3),
            "profile": [round(w) for w in self.profile],
            "counted": self.counted,
            "reason": self.reason,
            **({"merged": self.merged} if self.merged else {}),
        }

    def summary(self) -> dict[str, Any]:
        """For the diagnostics (§4.2.1): without the profile."""
        return {
            "start": self.start.isoformat(),
            "minutes": self.minutes,
            "kwh": round(self.kwh, 3),
            "peak_w": round(self.peak_w),
            "counted": self.counted,
            "reason": self.reason,
            **({"merged": self.merged} if self.merged else {}),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Run:
        return cls(
            datetime.fromisoformat(data["start"]),
            int(data["minutes"]),
            float(data["kwh"]),
            tuple(float(w) for w in data["profile"]),
            bool(data.get("counted", True)),
            data.get("reason"),
            int(data.get("merged") or 0),
        )


def merge_runs(runs: Iterable[Run], kind: str | None = None) -> list[Run]:
    """One run per period: runs of the same appliance that overlap in time become one.

    OPDRACHT-herstart-standby §4: reading the history again from another start found a run again
    with a later start (a dishwasher run inside an earlier one, seven washer runs for one wash).
    The merged run takes the earliest start and the latest end; per minute the higher power of
    the two (they measured the same plug), and the energy at least that of each."""
    out: list[Run] = []
    # A dishwasher's drying pause: a run that starts within its off time after the last one is the
    # same run (runs split before this rule are joined again).
    gap = timedelta(minutes=OFF_MINUTES[kind]) if kind in OFF_MINUTES else timedelta(0)
    for run in sorted(runs, key=lambda r: r.start):
        if not out or run.start >= out[-1].end + gap:
            out.append(run)
            continue
        first = out[-1]
        start, end = first.start, max(first.end, run.end)
        minutes = round((end - start).total_seconds() / 60)
        profile = [0.0] * minutes
        for part in (first, run):
            offset = round((part.start - start).total_seconds() / 60)
            for i, watts in enumerate(part.profile):
                if 0 <= offset + i < minutes:
                    profile[offset + i] = max(profile[offset + i], watts)
        kwh = max(first.kwh, run.kwh, sum(profile) / 60_000)
        merged = Run(start, minutes, kwh, tuple(profile), first.counted, first.reason, first.merged + run.merged + 1)
        out[-1] = judge_run(merged, kind) if kind is not None else merged
    return out


def judge_run(run: Run, kind: str) -> Run:
    """Count a run only when it looks like one of this kind (§4.2.2): a heating element of at least
    1 000 W for 3 minutes (not for a heat-pump dryer) and the kind's minimum energy. Kind *other*:
    every run counts."""
    minimum = MIN_KWH.get(kind)
    if minimum is None:
        return run
    if run.kwh < minimum:
        return replace(run, counted=False, reason="too_small")
    if kind in NEEDS_HEATING and sum(1 for w in run.profile if w >= HEATING_W) < HEATING_MINUTES:
        return replace(run, counted=False, reason="no_heating")
    return replace(run, counted=True, reason=None)


def base_power(samples: Sequence[tuple[datetime, float]], hours: float = 24.0) -> float:
    """The plug's base (W): the 10th percentile over time of the last ``hours`` (a boiling-water tap
    keeping its water hot, a TV on standby). Time-weighted: a state counts as long as it held."""
    ordered = sorted(samples)
    if len(ordered) < 2 or (ordered[-1][0] - ordered[0][0]).total_seconds() < BASE_MIN_HOURS * 3600:
        return 0.0
    cutoff = ordered[-1][0] - timedelta(hours=hours)
    spans: list[tuple[float, float]] = []
    for (t0, w), (t1, _) in pairwise(ordered):
        start = max(t0, cutoff)
        if t1 > start:
            spans.append((w, (t1 - start).total_seconds()))
    total = sum(d for _, d in spans)
    if total <= 0:
        return 0.0
    spans.sort()
    seen = 0.0
    for watts, duration in spans:
        seen += duration
        if seen >= BASE_PERCENTILE * total:
            return min(max(watts, 0.0), BASE_MAX_W) if watts <= BASE_MAX_W else 0.0
    return 0.0


def detect_runs(
    samples: Sequence[tuple[datetime, float]],
    *,
    on_w: float | None = None,
    min_minutes: float = 10.0,
    off_minutes: float | None = None,
    kind: str | None = None,
    window_start: datetime | None = None,
) -> list[Run]:
    """Runs in a power series (W, held until the next state change): above ``on_w`` for at
    least ``min_minutes``; a run ends once it stays below for ``off_minutes``. Short pulses (a
    boiling-water tap on the same plug) are left out by the minimum length.

    ``on_w`` None: the plug's base + 5 W, at least 5 W. A tap on the same plug that keeps its
    water hot (8 W) kept the plug above 5 W, so a run never ended (§4.1: a "dishwasher run" of
    94 min at 38 W). ``kind``: judge each run (``counted``, ``reason``)."""
    runs: list[Run] = []
    ordered = sorted(samples)
    if not ordered:
        return runs
    if off_minutes is None:
        off_minutes = off_minutes_for(kind)
    if on_w is None:
        on_w = run_threshold(kind, base_power(ordered))
    start: datetime | None = None
    off_since: datetime | None = None
    points: list[tuple[datetime, float]] = []

    def close(end: datetime) -> None:
        assert start is not None
        if window_start is not None and start <= window_start:
            return  # §4.2.3: already running when the window began: only a part of it
        if (end - start).total_seconds() / 60 >= min_minutes:
            runs.append(_run([p for p in points if p[0] < end], start, end))

    # With a long off time (a dishwasher drying) a short pulse during the pause (a boiling-water
    # tap on the same plug heating up for a minute) does not keep the run going: only an on-period
    # of PULSE_MINUTES or more continues it.
    pulse = PULSE_MINUTES if off_minutes > 5.0 else 0.0
    back_since: datetime | None = None
    pulse_points: list[tuple[datetime, float]] = []
    for when, watts in ordered:
        if back_since is not None and (watts <= on_w or (when - back_since).total_seconds() / 60 >= pulse):
            if watts > on_w or (when - back_since).total_seconds() / 60 >= pulse:
                off_since = None  # a real on-period after the pause: the same run goes on
                points.extend(pulse_points)
            back_since, pulse_points = None, []
        if watts > on_w:
            if start is not None and off_since is not None and (when - off_since).total_seconds() / 60 > off_minutes:
                close(off_since)
                start = None
            if start is None:
                start, points = when, []
                off_since = None
            elif off_since is not None and pulse > 0:
                back_since = back_since or when
                pulse_points.append((when, watts))
                continue
            off_since = None
        elif start is not None and off_since is None:
            off_since = when
        if start is not None:
            points.append((when, watts))
    if start is not None and off_since is not None and (ordered[-1][0] - off_since).total_seconds() / 60 >= off_minutes:
        close(off_since)
    return [judge_run(r, kind) for r in runs] if kind is not None else runs


def hourly_energy(runs: Iterable[Run]) -> dict[datetime, float]:
    """kWh of the runs per hour (start of the hour in UTC): what the plug used in real runs,
    without short pulses of something else on the same plug (a boiling-water tap)."""
    out: dict[datetime, float] = {}
    for run in runs:
        start = run.start.astimezone(UTC)
        for minute, watts in enumerate(run.profile):
            moment = start + timedelta(minutes=minute)
            hour = moment.replace(minute=0, second=0, microsecond=0)
            out[hour] = out.get(hour, 0.0) + watts / 60_000
    return out


class RunMeter:
    """Live energy of the runs on one plug: an on-period counts once it lasts ``min_minutes``
    (then from its start), and ends after ``off_minutes`` below ``on_w``. Shorter on-periods
    (pulses of a boiling-water tap on the same plug) are not counted."""

    def __init__(self, on_w: float = 5.0, min_minutes: float = 10.0, off_minutes: float = 5.0) -> None:
        self.on_w, self.min_s, self.off_s = on_w, min_minutes * 60, off_minutes * 60
        self.on_since: datetime | None = None
        self.off_since: datetime | None = None
        self.in_run = False
        self.pending = 0.0

    def add(self, t0: datetime, t1: datetime, watts: float) -> float:
        """Energy (kWh) of the run part of [t0, t1) with constant ``watts``."""
        if t1 <= t0:
            return 0.0
        kwh = watts * (t1 - t0).total_seconds() / 3_600_000
        if watts > self.on_w:
            if self.on_since is None:
                self.on_since, self.pending, self.in_run = t0, 0.0, False
            self.off_since = None
            if self.in_run:
                return kwh
            self.pending += kwh
            if (t1 - self.on_since).total_seconds() >= self.min_s:
                self.in_run, counted, self.pending = True, self.pending, 0.0
                return counted
            return 0.0
        if self.on_since is None:
            return 0.0
        if self.off_since is None:
            self.off_since = t0
        counted = kwh if self.in_run else 0.0
        if (t1 - self.off_since).total_seconds() > self.off_s:
            self.on_since, self.off_since, self.in_run, self.pending = None, None, False, 0.0
        return counted


def _run(points: Sequence[tuple[datetime, float]], start: datetime, end: datetime) -> Run:
    """Mean power per minute from held state values between ``start`` and ``end``."""
    minutes = max(round((end - start).total_seconds() / 60), 1)
    energy = [0.0] * minutes  # W·min per minute
    for (t0, w), (t1, _) in zip(points, [*points[1:], (end, 0.0)], strict=False):
        a, b = max(t0, start), min(t1, end)
        while a < b:
            index = int((a - start).total_seconds() // 60)
            if index >= minutes:
                break
            edge = start + timedelta(minutes=index + 1)
            stop = min(b, edge)
            energy[index] += w * (stop - a).total_seconds() / 60
            a = stop
    profile = tuple(energy)
    return Run(start, minutes, profile_kwh(profile), profile)


def learned_profile(runs: Sequence[Run]) -> list[float] | None:
    """The profile of the counted runs (§4.2.3); None below MIN_RUNS.

    Energy = the median of kWh per run, duration = the median duration. The shape comes from the
    run closest to that median energy, stretched to the median duration and scaled to the median
    energy. Not a median per minute: the heating peaks of a washing machine fall at a different
    minute per programme, so per minute the low values won and the energy disappeared (0.078
    kWh per run where a run used 0.5–1 kWh)."""
    counted = [r for r in runs if r.counted and r.profile]
    if len(counted) < MIN_RUNS:
        return None
    energy = statistics.median(r.kwh for r in counted)
    length = max(int(statistics.median(r.minutes for r in counted)), 1)
    shape = min(counted, key=lambda r: abs(r.kwh - energy)).profile
    stretched = [shape[min(int(m * len(shape) / length), len(shape) - 1)] for m in range(length)]
    have = profile_kwh(stretched)
    if have <= 0:
        return None
    return [w * energy / have for w in stretched]


def quarter_energy(profile: Sequence[float], start: datetime) -> dict[datetime, float]:
    """kWh of a run per quarter (quarter start, in ``start``'s time zone)."""
    out: dict[datetime, float] = {}
    for minute, watts in enumerate(profile):
        at = start + timedelta(minutes=minute)
        quarter = at.replace(minute=at.minute - at.minute % 15, second=0, microsecond=0)
        out[quarter] = out.get(quarter, 0.0) + watts / 60 / 1000
    return out


DAYPARTS: Final = {"night": (0, 6), "morning": (6, 12), "afternoon": (12, 18), "evening": (18, 24)}
"""Parts of the day (local hours, end excluded) a planned run may lie in (29-11)."""
PART_ORDER: Final = ("morning", "afternoon", "evening", "night")
PARTS_HORIZON: Final = timedelta(hours=24)
"""With parts of the day, the run is planned within the next 24 hours."""


def in_parts(moment: datetime, parts: Sequence[str]) -> bool:
    """``moment`` (its own time zone: local) lies in one of the parts of the day."""
    return any(DAYPARTS[p][0] <= moment.hour < DAYPARTS[p][1] for p in parts if p in DAYPARTS)


def run_in_parts(start: datetime, minutes: int, parts: Sequence[str]) -> bool:
    """Every quarter of a run from ``start`` lies in the chosen parts of the day."""
    t = start
    while t < start + timedelta(minutes=max(minutes, 1)):
        if not in_parts(t, parts):
            return False
        t += QUARTER
    return True


def parts_from_window(window_from: str | None, window_until: str | None) -> list[str]:
    """The parts of the day an old window (from–until) overlaps, for appliances set up before."""
    if not window_until:
        return []

    def hour(hhmm: str) -> float:
        h, m = (int(x) for x in hhmm.split(":")[:2])
        return h + m / 60

    end = hour(window_until)
    begin = hour(window_from) if window_from else (end - 12) % 24
    span = (end - begin) % 24 or 24
    covered = {int(begin + i) % 24 for i in range(int(span))}
    return [p for p in PART_ORDER if any(DAYPARTS[p][0] <= h < DAYPARTS[p][1] for h in covered)]


@dataclass(slots=True)
class PlannedRun:
    """One announced run of an appliance."""

    appliance: str
    window_start: datetime
    window_end: datetime
    """The run should be done by then."""
    fixed_start: datetime | None = None
    after: str | None = None
    """Name of an appliance whose planned run must be done first (dryer after washer)."""
    best_start: datetime | None = None
    details: dict[str, Any] = field(default_factory=dict)
    parts: tuple[str, ...] = ()
    """Parts of the day the run must lie in (empty: anywhere in the window)."""
    signalled_at: datetime | None = None
    """When ZEPHYR said "start now" (B36 automatic start); the start is fixed from then on."""
    setting: str | None = None
    """The appliance's *Wanneer* setting the run was planned with; another one rebuilds it."""
    judged: tuple[tuple[datetime, float], ...] = ()
    """The starts the last placement judged, with the run's own cost (€), for the diagnostics."""
    minutes: int | None = None
    """This run's own duration (the chosen program's, from ``plan_appliance`` or the appliance's
    duration entity); None: the appliance's profile as it is."""

    @property
    def start(self) -> datetime | None:
        """The start to signal: the user's own time, else the advised one."""
        return self.fixed_start or self.best_start

    def as_dict(self) -> dict[str, Any]:
        return {
            "appliance": self.appliance,
            "window_start": self.window_start.isoformat(),
            "window_end": self.window_end.isoformat(),
            "fixed_start": None if self.fixed_start is None else self.fixed_start.isoformat(),
            "after": self.after,
            "parts": list(self.parts),
            "signalled_at": None if self.signalled_at is None else self.signalled_at.isoformat(),
            "setting": self.setting,
            "minutes": self.minutes,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PlannedRun:
        fixed = data.get("fixed_start")
        signalled = data.get("signalled_at")
        return cls(
            data["appliance"],
            datetime.fromisoformat(data["window_start"]),
            datetime.fromisoformat(data["window_end"]),
            None if fixed is None else datetime.fromisoformat(fixed),
            data.get("after"),
            parts=tuple(data.get("parts") or ()),
            signalled_at=None if signalled is None else datetime.fromisoformat(signalled),
            setting=data.get("setting"),
            minutes=int(data["minutes"]) if data.get("minutes") else None,
        )


def stretched(profile: Sequence[float], minutes: int) -> list[float]:
    """``profile`` (a value per minute) made ``minutes`` long with the same energy: a longer program
    draws the same energy over more time (an approximation: the shape is kept)."""
    length = len(profile)
    if length == 0 or minutes <= 0 or minutes == length:
        return list(profile)
    return [profile[min(i * length // minutes, length - 1)] * length / minutes for i in range(minutes)]


def run_profile(run: PlannedRun, profiles: Mapping[str, Sequence[float]]) -> list[float]:
    """The profile of this run: the appliance's, stretched to the run's own duration when it has one."""
    profile = list(profiles.get(run.appliance) or default_profile(OTHER))
    return stretched(profile, run.minutes) if run.minutes else profile


def candidates(run: PlannedRun, minutes: int, now: datetime, not_before: datetime | None = None) -> list[datetime]:
    """Starts every 15 min within the window (not in the past) that finish before its end."""
    if run.fixed_start is not None:
        return [run.fixed_start]
    first = max(run.window_start, now, not_before or run.window_start)
    first = first.replace(second=0, microsecond=0)
    if first.minute % 15:
        first += timedelta(minutes=15 - first.minute % 15)
    out = []
    start = first
    while start + timedelta(minutes=minutes) <= run.window_end:
        out.append(start)
        start += QUARTER
    if run.parts:
        fitting = [t for t in out if run_in_parts(t, minutes, run.parts)]
        if fitting:
            return fitting
        # The run does not fit whole in the chosen parts: at least start in one of them.
        out = [t for t in out if in_parts(t, run.parts)] or out
    return out or [first]  # a window too short: start as soon as possible


CostFn = Callable[[Mapping[datetime, float]], float]
"""Cost of the whole plan with this extra use per quarter (kWh)."""

RankFn = Callable[[Mapping[datetime, float]], float]
"""A quick estimate of the same cost (no full plan), only to choose which starts to judge."""

FULL_SEARCH: Final = 8
"""Up to this many starts every start is judged with the whole plan; above it a coarse search."""
COARSE_STEP: Final = 16
"""The coarse search judges every 16th start (four hours) ..."""
COARSE_STEP_ALONE: Final = 8
"""Every 8th start (two hours) when there is no quick estimate to add the cheapest ones."""
RANKED: Final = 4
"""... plus the 4 starts the quick estimate finds cheapest ..."""
REFINE: Final = 1
"""... and then the quarter on each side of the best one. 31-12: on a HA Green with 3 sets and a
horizon of 317 quarters each full plan took 3 s and a dishwasher 23 of them (68 s); now ~12."""


def _search(options: Sequence[datetime], judge: Callable[[datetime], float], rank: Callable[[datetime], float] | None) -> list[datetime]:
    """The starts to judge, in order; ``judge`` is called on each (it remembers the costs).

    Every start for a short list; otherwise every two hours, the quick estimate's cheapest few, and then
    the quarters around the best of those."""
    if len(options) <= FULL_SEARCH:
        return list(options)
    # Without the quick estimate the coarse grid alone must find the valleys: every two hours.
    chosen = list(options[:: COARSE_STEP if rank is not None else COARSE_STEP_ALONE])
    if options[-1] not in chosen:
        chosen.append(options[-1])
    if rank is not None:
        for start in sorted(options, key=rank)[:RANKED]:
            if start not in chosen:
                chosen.append(start)
    costs = {start: judge(start) for start in chosen}
    best = min(chosen, key=lambda t: (costs[t], options.index(t)))
    at = options.index(best)
    for i in range(max(at - REFINE, 0), min(at + REFINE + 1, len(options))):
        if options[i] not in costs:
            costs[options[i]] = judge(options[i])
            chosen.append(options[i])
    return chosen


MOVE_MIN_EUR: Final = 0.02
MOVE_MIN_SHARE: Final = 0.05
"""A start already chosen moves only for a saving of at least this (or this share of the run's cost):
the plan of an appliance does not jump back and forth for a cent (also not to "now" on a tie)."""
NEAR_MINUTES: Final = 30
NEAR_MIN_EUR: Final = 0.05
NEAR_MIN_SHARE: Final = 0.10
"""Within ``NEAR_MINUTES`` of the chosen start: only for a large saving."""


def _keep_previous(
    previous: datetime | None,
    best: tuple[float, datetime],
    options: Sequence[datetime],
    judge: Callable[[datetime], float],
    before: float,
    now: datetime,
) -> tuple[float, datetime] | None:
    """OPDRACHT-zephyr-api-appliance-plan-stability §4: the start chosen last time, when moving away
    from it saves too little. None: take ``best``."""
    if previous is None or previous == best[1] or previous not in options:
        return None
    cost = judge(previous)
    run_cost = abs(cost - before)
    near = previous - now <= timedelta(minutes=NEAR_MINUTES)
    need = max(NEAR_MIN_EUR, NEAR_MIN_SHARE * run_cost) if near else max(MOVE_MIN_EUR, MOVE_MIN_SHARE * run_cost)
    return (cost, previous) if cost - best[0] < need else None


def _choose(judged: Mapping[datetime, float], first: datetime) -> tuple[float, datetime]:
    """The start to plan: the earliest (``first``, "now") unless a later one saves CHEAPER_BY;
    then the earliest start within TIE of the cheapest (OPDRACHT-apparaat-start-trap: compared
    with the cheapest, not step by step with each cheaper start, which got stuck halfway)."""
    cheapest = min(judged.values())
    if judged[first] - cheapest < CHEAPER_BY:
        return judged[first], first
    start = min(t for t, value in judged.items() if value <= cheapest + TIE)
    return judged[start], start


def place_runs(
    runs: Sequence[PlannedRun],
    profiles: Mapping[str, Sequence[float]],
    now: datetime,
    cost: CostFn,
    rank: RankFn | None = None,
) -> dict[datetime, float]:
    """Choose the best start of every run, one after another; returns the total extra use.

    Every candidate is judged with the whole plan (``cost``), with the runs placed before it.
    Runs with ``after`` wait for the end of that appliance's planned run.
    """
    extra: dict[datetime, float] = {}
    ends: dict[str, datetime] = {}
    ordered = sorted(runs, key=lambda r: (r.after is not None, r.window_start))  # stable: announce order
    placed: float | None = None  # the cost with the runs placed so far (judged already)
    for run in ordered:
        profile = run_profile(run, profiles)
        minutes = len(profile)
        # Not before the end of this appliance's previous run, nor of the one it waits for.
        waits = [t for t in (ends.get(run.appliance), ends.get(run.after) if run.after else None) if t is not None]
        options = candidates(run, minutes, now, max(waits) if waits else None)
        # The plan without this run (its own cost is the difference): the last run's best, if any.
        before = placed if placed is not None else cost(dict(extra))

        def trial(start: datetime, profile: Sequence[float] = profile) -> dict[datetime, float]:
            out = dict(extra)
            for quarter, kwh in quarter_energy(profile, start).items():
                out[quarter] = out.get(quarter, 0.0) + kwh
            return out

        judged: dict[datetime, float] = {}

        def judge(
            start: datetime, judged: dict[datetime, float] = judged, trial: Callable[[datetime], dict[datetime, float]] = trial
        ) -> float:
            if start not in judged:
                judged[start] = cost(trial(start))
            return judged[start]

        def ranked(start: datetime, trial: Callable[[datetime], dict[datetime, float]] = trial) -> float:
            assert rank is not None
            return rank(trial(start))

        for start in _search(options, judge, ranked if rank is not None else None):
            judge(start)
        first_cost = judge(options[0])
        cheapest = min(sorted(judged), key=lambda t: judged[t])
        best = _choose(judged, options[0])
        previous = run.best_start
        kept = _keep_previous(previous, best, options, judge, before, now)
        moved_from = None
        if kept is not None:
            best = kept
        elif previous is not None and previous != best[1] and previous in options:
            moved_from = previous
        run.best_start = best[1]
        run.judged = tuple((t, round(judged[t] - before, 4)) for t in sorted(judged))
        run.details = {
            "cost": round(best[0] - before, 4),
            "cost_now": round(first_cost - before, 4),
            "saving": round(first_cost - best[0], 4),
            "kwh": round(profile_kwh(profile), 3),
            "minutes": minutes,
            # OPDRACHT-apparaat-start-trap: the cheapest start judged, to compare with the choice.
            "cheapest_start": cheapest.isoformat(),
            "cheapest_cost": round(judged[cheapest] - before, 4),
        }
        if moved_from is not None:
            # §3: why it moved: the start it had and what that would cost now.
            run.details["moved_from"] = moved_from.isoformat()
            run.details["moved_from_cost"] = round(judge(moved_from) - before, 4)
        for quarter, kwh in quarter_energy(profile, best[1]).items():
            extra[quarter] = extra.get(quarter, 0.0) + kwh
        placed = best[0]
        ends[run.appliance] = best[1] + timedelta(minutes=minutes)
    return extra


def standard_window(now: datetime, window_from: str | None, window_until: str) -> tuple[datetime, datetime]:
    """The window of a run planned with the button, in ``now``'s time zone.

    ``window_from`` empty: from now. ``window_until`` before (or at) the opening: the next
    day. A window that is already over today: tomorrow's.
    """

    def at(day: datetime, hhmm: str) -> datetime:
        hour, minute = (int(x) for x in hhmm.split(":")[:2])
        return day.replace(hour=hour, minute=minute, second=0, microsecond=0)

    if not window_from:
        end = at(now, window_until)
        if end <= now:
            end += timedelta(days=1)
        return now, end
    start, end = at(now, window_from), at(now, window_until)
    if end <= start:
        end += timedelta(days=1)
    if now >= end:
        start, end = start + timedelta(days=1), end + timedelta(days=1)
    return max(start, now), end


def ready_window(now: datetime, not_before: str | None, ready: str, minutes: int = 0) -> tuple[datetime, datetime]:
    """OPDRACHT-apparaat-niet-voor-backend: *Klaar om* with *Niet vóór*: from the next ``not_before``
    (or now, when that is later) to the next ``ready`` after it; across midnight allowed (20:00 →
    07:00). Inside a window that opened yesterday evening (03:00 in 20:00–07:00): from now to this
    morning's ``ready``. Without ``not_before``: from now to the next ``ready`` (as before).

    ``minutes``: the length of a run. A ``ready`` the run can no longer make (*Klaar om* 22:30 at
    21:00 with a run of 2.5 hours) is passed, like a ``ready`` earlier today: the next one counts.
    Without ``not_before`` the window then starts now, else at the next ``not_before``."""
    start, end = _ready_window(now, not_before, ready)
    first = start.replace(second=0, microsecond=0)
    if first < start:
        first += timedelta(minutes=1)
    if first.minute % 15:
        first += timedelta(minutes=15 - first.minute % 15)
    if minutes > 0 and first + timedelta(minutes=minutes) > end:
        next_start, end = _ready_window(end, not_before, ready)
        start = now if not not_before else next_start
    return start, end


def _ready_window(now: datetime, not_before: str | None, ready: str) -> tuple[datetime, datetime]:
    if not not_before:
        return standard_window(now, "", ready)

    def at(hhmm: str) -> datetime:
        hour, minute = (int(x) for x in hhmm.split(":")[:2])
        return now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    day = timedelta(days=1)
    start, end = at(not_before), at(ready)
    if end <= start:
        end += day
    if start - day <= now < end - day:
        return now, end - day  # still in the window that opened yesterday
    if now >= end:
        start, end = start + day, end + day
    return max(start, now), end


def not_before_for(deadline: datetime, not_before: str) -> datetime:
    """The last ``not_before`` (HH:MM, in ``deadline``'s time zone) before ``deadline``."""
    hour, minute = (int(x) for x in not_before.split(":")[:2])
    start = deadline.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return start - timedelta(days=1) if start >= deadline else start


START_GRACE = timedelta(minutes=30)
"""A start missed by at most this long (HA was down) is still signalled; "start now" stays on this long."""


def due_starts(planned: list[PlannedRun], now: datetime) -> list[PlannedRun]:
    """Planned runs whose start has come and that were not signalled yet (B36 automatic start)."""
    return [
        r
        for r in planned
        if r.signalled_at is None and r.start is not None and r.start <= now < r.start + START_GRACE and now < r.window_end
    ]


def starting(planned: list[PlannedRun], appliance: str, now: datetime) -> PlannedRun | None:
    """The run of this appliance that ZEPHYR said to start in the last ``START_GRACE``."""
    return next(
        (r for r in planned if r.appliance == appliance and r.signalled_at is not None and now - r.signalled_at < START_GRACE),
        None,
    )


NAME_MAX: Final = 40
"""OPDRACHT-naam-apparaten-wijzigen §1: a name of 1–40 characters, unique among the appliances."""
_ENTITY_ID = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
KIND_NAMES: Final = {
    "nl": {DISHWASHER: "Vaatwasser", WASHER: "Wasmachine", DRYER_HEAT_PUMP: "Droger", DRYER_CONDENSER: "Droger", OTHER: "Apparaat"},
    "en": {DISHWASHER: "Dishwasher", WASHER: "Washing machine", DRYER_HEAT_PUMP: "Dryer", DRYER_CONDENSER: "Dryer", OTHER: "Appliance"},
}
"""A name when nothing better is known (no name typed, no plug with a name)."""


def looks_like_entity_id(name: str) -> bool:
    """``sensor.energy_socket_vermogen_2``: an entity id, not a name for people."""
    return bool(_ENTITY_ID.match(name.strip()))


def name_error(name: str, others: Iterable[str]) -> str | None:
    """``name_empty``, ``name_long`` or ``name_taken`` (the same name in another letter case), else None."""
    name = name.strip()
    if not name:
        return "name_empty"
    if len(name) > NAME_MAX:
        return "name_long"
    if name.lower() in {o.strip().lower() for o in others}:
        return "name_taken"
    return None


def unique_name(name: str, others: Iterable[str]) -> str:
    """``name``, or ``name 2``, ``name 3`` … when it is taken."""
    taken = {o.strip().lower() for o in others}
    if name.lower() not in taken:
        return name
    n = 2
    while f"{name} {n}".lower() in taken:
        n += 1
    return f"{name} {n}"
