"""Write tests and small demand: the numbers MEET-W9 needs (smallest sensible power per model).

``summarize`` turns the reports of one write test into what the measurement asks per step:
reached AC power, deviation, stability, time to within ±10 W, DC power, efficiency and the effect
on the P1. ``IdleSmall`` counts how long, and with how much grid import, the engine stood still
because the demand was below ``min_power`` (the cost of that limit, per 24 h).
"""

from __future__ import annotations

import statistics
from collections import deque
from collections.abc import Mapping, Sequence
from typing import Any, Final

SETTLED_S: Final = 40.0
"""The last this many seconds of a test count as settled (MEET-W9 §4)."""
WITHIN_W: Final = 10.0
WITHIN_SHARE: Final = 0.10


STARTED_W: Final = 10.0
"""A set that averages less than this over the settled part did not start (OPDRACHT-meting-klein-vermogen-meerdere-sets §4)."""


def _moments(reports: Sequence[Mapping[str, Any]], deliver: bool) -> dict[float, dict[str, float]]:
    """Per moment the sum over the given reports (reports are recorded together every ~2 s)."""
    moments: dict[float, dict[str, float]] = {}
    for r in reports:
        m = moments.setdefault(float(r["t"]), {"ac": 0.0, "dc": 0.0, "p1": float("nan"), "meter": 0.0, "metered": 0.0, "n": 0.0})
        m["ac"] += float(r["home"] if deliver else r["grid_in"])
        m["n"] += 1
        if r.get("meter") is not None:
            # OPDRACHT-ac-meter-per-set §D: the set's own meter (+ charging), as a size like ``ac``.
            m["meter"] += abs(float(r["meter"]))
            m["metered"] += 1
        m["dc"] += abs(float(r.get("dc") or 0.0))
        if r.get("p1") is not None:
            m["p1"] = float(r["p1"])
    return moments


def _numbers(moments: dict[float, dict[str, float]], target: float, duration: float, deliver: bool) -> dict[str, Any]:
    times = sorted(moments)
    start_settled = max(duration - SETTLED_S, 0.0)
    settled = [moments[t] for t in times if t >= start_settled] or [moments[t] for t in times]
    ac = [m["ac"] for m in settled]
    dc = [m["dc"] for m in settled]
    band = max(WITHIN_W, target * WITHIN_SHARE)
    within = next((t for t in times if abs(moments[t]["ac"] - target) <= band), None)
    ac_mean = statistics.fmean(ac)
    dc_mean = statistics.fmean(dc)
    metered = [m["meter"] for m in settled if m.get("n") and m.get("metered") == m.get("n")]
    efficiency = None
    if ac_mean > 0 and dc_mean > 0:
        efficiency = ac_mean / dc_mean if deliver else dc_mean / ac_mean
    return {
        "samples": len(settled),
        "ac_w": round(ac_mean, 1),
        "deviation_w": round(ac_mean - target, 1),
        "stdev_w": round(statistics.pstdev(ac), 1) if len(ac) > 1 else 0.0,
        "dc_w": round(dc_mean, 1),
        "efficiency": None if efficiency is None else round(efficiency, 3),
        "meter_w": round(statistics.fmean(metered), 1) if metered else None,
        "within_10w_s": None if within is None else round(within, 1),
        "_p1": [m["p1"] for m in settled if m["p1"] == m["p1"]],
    }


def summarize(test: Mapping[str, Any]) -> dict[str, Any]:
    """Per test what MEET-W9 §4 reads per step. ``power`` is asked of every set, so the total is
    compared with ``power`` × the sets in the reports (``target_w``); ``sets`` has the same numbers
    per set, and ``not_started`` the sets that stayed at about 0 W (OPDRACHT-meting-klein-vermogen-meerdere-sets)."""
    power = int(test.get("power") or 0)
    duration = float(test.get("duration") or 0.0)
    reports: Sequence[Mapping[str, Any]] = test.get("reports") or []
    if not power or not reports:
        return {"power": power, "samples": 0}
    deliver = power < 0
    target = abs(power)
    numbers = sorted({r.get("set") for r in reports}, key=lambda n: (n is None, n if isinstance(n, int) else 0))
    total = _numbers(_moments(reports, deliver), target * len(numbers), duration, deliver)
    p1 = total.pop("_p1")
    p1_before = test.get("p1_before")
    out: dict[str, Any] = {
        "power": power,
        "target_w": target * len(numbers),
        **total,
        "p1_before_w": None if p1_before is None else round(float(p1_before)),
        "p1_w": round(statistics.fmean(p1)) if p1 else None,
        "smart_mode": reports[-1].get("smartMode"),
        "ac_mode": reports[-1].get("acMode"),
    }
    if len(numbers) > 1:
        sets = []
        for number in numbers:
            one = _numbers(_moments([r for r in reports if r.get("set") == number], deliver), target, duration, deliver)
            one.pop("_p1")
            sets.append({"set": number, **one, "started": one["ac_w"] >= min(STARTED_W, target / 2)})
        out["sets"] = sets
        not_started = [s["set"] for s in sets if not s["started"]]
        if not_started:
            out["not_started"] = not_started
    elif total["ac_w"] < min(STARTED_W, target / 2):
        out["not_started"] = numbers
    return out


class IdleSmall:
    """Seconds and grid import while the reason was ``idle_small``, over the last 24 h."""

    WINDOW: Final = 24 * 3600.0
    MAX_STEP_S: Final = 30.0

    def __init__(self) -> None:
        self._parts: deque[tuple[float, float, float]] = deque()
        """(monotonic time, seconds, Wh from the grid)."""
        self._last: float | None = None
        self._idle = False
        self._starts: deque[float] = deque()

    def add(self, now: float, idle: bool, grid_w: float | None) -> None:
        """A step at ``now``: it counts from the step before (at most ``MAX_STEP_S``)."""
        last, self._last = self._last, now
        if idle and not self._idle:
            self._starts.append(now)
        self._idle = idle
        if idle and last is not None:
            seconds = min(max(now - last, 0.0), self.MAX_STEP_S)
            wh = max(grid_w or 0.0, 0.0) * seconds / 3600
            self._parts.append((now, seconds, wh))
        self._prune(now)

    def _prune(self, now: float) -> None:
        while self._parts and now - self._parts[0][0] > self.WINDOW:
            self._parts.popleft()
        while self._starts and now - self._starts[0] > self.WINDOW:
            self._starts.popleft()

    def view(self, now: float) -> dict[str, Any]:
        self._prune(now)
        return {
            "seconds": round(sum(p[1] for p in self._parts)),
            "kwh": round(sum(p[2] for p in self._parts) / 1000, 3),
            "times": len(self._starts),
        }
