"""A set that delivers (or charges) less than its own limit: a shortfall (OPDRACHT-set-vermogen-temperatuur).

3-12: after ±2 h at 2.4 kW the set went down in steps of ±87 W to 1.7 kW, while it reported
``outputLimit`` 2 400 (what ZEPHYR sent) and no lower maximum. Most likely heat. The set does
not say so: only its measured power shows it.

Per set, from its reports:

- a **shortfall period** starts when the measured power stays more than ``max(100 W, 5 %)``
  below the limit the set reports for ``START_AFTER_S``;
- not while starting (the limit changed less than ``START_GRACE_S`` ago and the set moves: the count pauses),
  near the end of the direction (charging: within 3 % of the maximum SOC or above 90 %;
  delivering: within 3 % of the minimum SOC), calibrating, in bypass or with a fault. A full
  battery that delivers is not an exception (6-12: stuck at 445 W at 97 %, never reported);
- during the period the set's power is **capped** at what it measures plus ``HEADROOM_W`` (the
  distributor gives the rest to another set; one set: the setpoint stops rising). When the set
  cools down it reaches the cap and the cap rises with it;
- the period ends when the set does what it is asked for ``END_AFTER_S`` (it cooled down, or
  the demand fell below what it can do), the direction changes, or an exception applies;
- a likely cause: ``heat`` (inverter or warmest pack ≥ 40 °C, or ≥ 10 °C above the start of
  the block), ``low_soc`` (began below 20 %), ``stuck`` (OPDRACHT-set-hangt-tekort-en-herstart:
  at most 60 % of the limit, the measured power moving less than 15 W over 5 min while the limit
  moved; a flat line that does not follow the command; it stays until the period ends), else
  ``unknown``.

The check on a second controller compares limits, not power: a shortfall never counts there.

Pure Python.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Final

START_AFTER_S: Final = 60.0
END_AFTER_S: Final = 30.0
START_GRACE_S: Final = 30.0
"""After a limit change the set is still ramping (starts take up to ±25 s)."""
RAMP_W: Final = 50.0
"""Within ``START_GRACE_S`` the set counts as ramping when it moved this much since the change."""
MIN_GAP_W: Final = 100.0
GAP_SHARE: Final = 0.05
HEADROOM_W: Final = 150.0
CAP_STEP_W: Final = 100.0
"""The cap moves only by this much or more (fewer writes to the set)."""
SOC_MARGIN: Final = 3.0
CHARGE_TAPER_SOC: Final = 90.0
HOT_C: Final = 40.0
WARMER_C: Final = 10.0
WARM_FLOOR_C: Final = (35.0, 30.0)
"""(inverter, pack): "warmer than at the start of the block" counts as heat only from these up. An
inverter going from 24 to 34 °C at 800 W is normal, not heat that limits the set
(OPDRACHT-tekort-oorzaak-warmte-of-bijna-vol)."""
NEAR_FULL_MARGIN: Final = 15.0
"""Charging within this many points of the upper limit: the set slows down near full (``near_full``)."""
LOW_SOC: Final = 20.0
PACK_SPREAD: Final = 10.0
"""Points between the fullest and emptiest pack from which the set balances them (``pack_imbalance``)."""
PACK_FULL_MARGIN: Final = 3.0
"""Charging: a pack above the upper limit minus this many points limits the set (``pack_low``)."""
STUCK_WINDOW_S: Final = 300.0
STUCK_FLAT_W: Final = 15.0
STUCK_SHARE: Final = 0.6
STUCK_LIMIT_MOVE_W: Final = 50.0
"""The limit must have moved at least this much in the window: the set did not follow."""
FROM_STANDBY_S: Final = 900.0
"""A period that starts within this long after both limits were 0 counts as "from standby"."""
KEEP: Final = 10
DAY_S: Final = 86_400.0


@dataclass(slots=True)
class Sample:
    """One report of a set, as the watch needs it."""

    at: float
    """Monotonic seconds."""
    wall: str
    """ISO time (for the log and diagnostics)."""
    direction: int
    """+1 charging, −1 delivering, 0 neither (both limits 0)."""
    limit_w: float
    """The limit the set reports in that direction."""
    measured_w: float
    """What it does in that direction (≥ 0)."""
    soc: float
    min_soc: float
    max_soc: float
    inv_temp_c: float | None = None
    pack_temp_c: float | None = None
    excluded: bool = False
    """Calibrating, bypass or a fault: never a shortfall."""
    packs: tuple[dict[str, Any], ...] = ()
    """Per pack: power (W), state and highest cell voltage; kept at the start of a period."""
    pv_w: float = 0.0
    """Solar into the set (W): a charging shortfall with solar says nothing about its maximum."""


@dataclass(slots=True)
class Period:
    direction: int
    start: str
    start_at: float
    limit_w: float
    soc_start: float
    temp_start: tuple[float | None, float | None]
    block_temp: tuple[float | None, float | None]
    end: str | None = None
    end_at: float | None = None
    soc_end: float | None = None
    low_w: float = 0.0
    sum_w: float = 0.0
    count: int = 0
    temp_max: list[float | None] = field(default_factory=lambda: [None, None])
    cause: str = "unknown"
    cap_w: float | None = None
    stuck: bool = False
    asked_w: float | None = None
    """Stuck: the highest limit asked in the window that showed it."""
    stuck_at: float | None = None
    from_standby: bool = False
    packs_start: list[dict[str, Any]] = field(default_factory=list)
    max_soc: float | None = None
    """The upper limit at the start (charging: a pack near it limits the set)."""
    pv_max_w: float = 0.0
    set_limit_w: float | None = None
    """OPDRACHT-laadmaximum-per-set-leren: the set's learned (or so far seen) charging maximum."""

    def add(self, s: Sample) -> None:
        self.low_w = s.measured_w if self.count == 0 else min(self.low_w, s.measured_w)
        self.sum_w += s.measured_w
        self.count += 1
        self.soc_end = s.soc
        self.pv_max_w = max(self.pv_max_w, s.pv_w)
        for i, t in enumerate((s.inv_temp_c, s.pack_temp_c)):
            if t is not None and (self.temp_max[i] is None or t > self.temp_max[i]):  # type: ignore[operator]
                self.temp_max[i] = t
        self.cause = _cause(self)

    def as_dict(self) -> dict[str, Any]:
        return {
            "direction": "charge" if self.direction > 0 else "deliver",
            "start": self.start,
            "end": self.end,
            "limit_w": round(self.limit_w),
            "low_w": round(self.low_w),
            "mean_w": round(self.sum_w / self.count) if self.count else None,
            "soc_start": self.soc_start,
            "soc_end": self.soc_end,
            "inv_temp_start_c": self.temp_start[0],
            "pack_temp_start_c": self.temp_start[1],
            "inv_temp_max_c": self.temp_max[0],
            "pack_temp_max_c": self.temp_max[1],
            "cause": self.cause,
            "asked_w": None if self.asked_w is None else round(self.asked_w),
            "from_standby": self.from_standby,
            "packs_start": self.packs_start,
            # The emptiest and fullest pack at the start, for the panel's text (pack_low, pack_imbalance).
            "pack_soc_min": min(_pack_socs(self), default=None),
            "pack_soc_max": max(_pack_socs(self), default=None),
            "pv_max_w": round(self.pv_max_w),
            "set_limit_w": None if self.set_limit_w is None else round(self.set_limit_w),
        }


def _pack_socs(p: Period) -> list[float]:
    """The packs' SOC at the start; a pack without one (0, not reported) left out."""
    return [float(x["soc"]) for x in p.packs_start if isinstance(x.get("soc"), int | float) and x["soc"] > 0]


def _cause(p: Period) -> str:
    """Why the set does less than asked. A known cause goes before ``stuck``: then a restart is no help
    (OPDRACHT-vast-melding-lage-pack). ``pack_low``: one pack of a tower near empty (delivering) or
    full (charging) while the set's mean SOC is not; the battery management limits to it.
    ``pack_imbalance``: the packs ``PACK_SPREAD`` points or more apart; the set evens them out."""
    for now, block, floor in zip(p.temp_max, p.block_temp, WARM_FLOOR_C, strict=True):
        if now is not None and (now >= HOT_C or (block is not None and now >= floor and now - block >= WARMER_C)):
            return "heat"
    if p.direction > 0 and p.soc_start >= (p.max_soc if p.max_soc is not None else 100.0) - NEAR_FULL_MARGIN:
        return "near_full"  # from the set's SOC, also when the packs' SOC is missing
    if p.soc_start < LOW_SOC:
        return "low_soc"
    socs = _pack_socs(p)
    if socs:
        if p.direction < 0 and min(socs) < LOW_SOC:
            return "pack_low"
        if p.direction > 0 and p.max_soc is not None and max(socs) > p.max_soc - PACK_FULL_MARGIN:
            return "pack_low"
        if len(socs) > 1 and max(socs) - min(socs) >= PACK_SPREAD:
            return "pack_imbalance"
    if _at_set_limit(p):
        return "set_limit"
    return "stuck" if p.stuck else "unknown"


SET_LIMIT_SPREAD: Final = 0.10


def _at_set_limit(p: Period) -> bool:
    """Charging, without solar, at about the set's own learned maximum: it does not charge faster
    (likely the number of packs), no fault (OPDRACHT-laadmaximum-per-set-leren §3)."""
    if p.direction <= 0 or p.set_limit_w is None or p.count == 0 or p.pv_max_w >= 50.0:
        return False
    mean = p.sum_w / p.count
    return abs(mean - p.set_limit_w) <= SET_LIMIT_SPREAD * p.set_limit_w


CAUSES: Final = ("heat", "low_soc", "near_full", "pack_low", "pack_imbalance", "set_limit", "stuck", "unknown")
QUIET_CAUSES: Final = ("heat", "low_soc", "near_full", "pack_low", "pack_imbalance", "set_limit")
"""A known cause: a restart does not help, so no notification in HA (the panel shows it). Only a set
that seems stuck without one gets the notification (restart it)."""


class ShortfallWatch:
    """The shortfall periods of one set."""

    def __init__(self) -> None:
        self.period: Period | None = None
        self.periods: deque[Period] = deque(maxlen=KEEP)
        self._short_since: float | None = None
        self._ok_since: float | None = None
        self._limit: tuple[int, float] | None = None
        self._limit_at: float | None = None
        self._block: tuple[int, float | None, float | None] | None = None
        """Direction and temperatures when the set began working in it (for ``heat``)."""
        self.ended: Period | None = None
        """The period that ended at the last update (for the log)."""
        self.started: Period | None = None
        self.became_stuck: Period | None = None
        """The period whose cause became ``stuck`` at the last update (for the log)."""
        self._recent: deque[tuple[float, float, float]] = deque()
        """(at, measured, limit) of the last ``STUCK_WINDOW_S`` in one direction."""
        self._idle_at: float | None = None
        self._limit_measured = 0.0
        """What the set did when its limit last changed: a set that moves since then is ramping."""
        self.set_limit_w: float | None = None
        """Set by the controller: the set's learned charging maximum (``set_limit``)."""

    def cap(self) -> tuple[int, float] | None:
        """(direction, W) the set can do now during a period: what it measures plus ``HEADROOM_W``,
        moved only in steps of ``CAP_STEP_W``. None outside a period."""
        p = self.period
        if p is None or p.cap_w is None:
            return None
        return p.direction, p.cap_w

    def update(self, s: Sample) -> None:
        self.started = self.ended = self.became_stuck = None
        if s.direction == 0:
            self._idle_at = s.at
        if self._recent and (s.direction == 0 or s.at - self._recent[-1][0] > STUCK_WINDOW_S):
            self._recent.clear()
        if s.direction != 0:
            self._recent.append((s.at, s.measured_w, s.limit_w))
            while self._recent and s.at - self._recent[0][0] > STUCK_WINDOW_S:
                self._recent.popleft()
        if self._limit is None or self._limit[0] != s.direction or abs(self._limit[1] - s.limit_w) > 20:
            self._limit, self._limit_at, self._limit_measured = (s.direction, s.limit_w), s.at, s.measured_w
        if s.direction == 0 or s.limit_w <= 0:
            self._block = None
        elif self._block is None or self._block[0] != s.direction:
            self._block = (s.direction, s.inv_temp_c, s.pack_temp_c)
        p = self.period
        exception = self._exception(s)
        gap = max(MIN_GAP_W, GAP_SHARE * s.limit_w)
        if p is not None:
            if exception or s.direction != p.direction:
                self._end(s)
                return
            self._check_stuck(p, s)
            p.set_limit_w = self.set_limit_w
            p.add(s)
            self._move_cap(p, s.measured_w)
            # The set does what it is asked (the limit now, perhaps the cap or a lower demand).
            if s.measured_w >= s.limit_w - gap:
                self._ok_since = self._ok_since if self._ok_since is not None else s.at
                if s.at - self._ok_since >= END_AFTER_S:
                    self._end(s)
            else:
                self._ok_since = None
            return
        short = not exception and s.measured_w < s.limit_w - gap
        ramping = s.measured_w < RAMP_W or abs(s.measured_w - self._limit_measured) >= RAMP_W  # starting or moving
        if short and ramping and self._limit_at is not None and s.at - self._limit_at < START_GRACE_S:
            return  # still ramping after a new limit: the count pauses. A flat line counts on
            # (6-12: a new limit every 15–60 s, the set stayed at 445 W).
        if not short:
            self._short_since = None
            return
        self._short_since = self._short_since if self._short_since is not None else s.at
        if s.at - self._short_since < START_AFTER_S:
            return
        block = self._block or (s.direction, None, None)
        self.period = Period(
            direction=s.direction,
            start=s.wall,
            start_at=self._short_since,
            limit_w=s.limit_w,
            soc_start=s.soc,
            temp_start=(s.inv_temp_c, s.pack_temp_c),
            block_temp=(block[1], block[2]),
            from_standby=self._idle_at is not None and self._short_since - self._idle_at <= FROM_STANDBY_S,
            packs_start=[dict(x) for x in s.packs],
            max_soc=s.max_soc,
            set_limit_w=self.set_limit_w,
        )
        self._check_stuck(self.period, s)
        self.period.add(s)
        self._move_cap(self.period, s.measured_w)
        self._ok_since = None
        self.started = self.period

    def _check_stuck(self, p: Period, s: Sample) -> None:
        """A flat line under a moving limit: the set does not follow its command (6-12)."""
        if p.stuck or len(self._recent) < 2 or self._recent[-1][0] - self._recent[0][0] < STUCK_WINDOW_S - 30:
            return
        measured = [m for _, m, _ in self._recent]
        limits = [lim for _, _, lim in self._recent]
        if (
            max(measured) - min(measured) < STUCK_FLAT_W
            and max(limits) - min(limits) >= STUCK_LIMIT_MOVE_W
            and max(measured) <= STUCK_SHARE * max(limits)
        ):
            p.stuck, p.asked_w = True, max(limits)
            p.stuck_at = s.at
            self.became_stuck = p

    @staticmethod
    def _move_cap(p: Period, measured_w: float) -> None:
        new = measured_w + HEADROOM_W
        if p.cap_w is None or abs(new - p.cap_w) >= CAP_STEP_W:
            p.cap_w = min(new, p.limit_w)

    def _exception(self, s: Sample) -> bool:
        if s.excluded or s.direction == 0 or s.limit_w <= 0:
            return True
        if s.direction > 0:  # charging tapers off near full
            return s.soc >= s.max_soc - SOC_MARGIN or s.soc > CHARGE_TAPER_SOC
        return s.soc <= s.min_soc + SOC_MARGIN  # delivering tapers off near empty, not when full

    def _end(self, s: Sample) -> None:
        p = self.period
        if p is None:
            return
        p.end, p.end_at = s.wall, s.at
        self.periods.append(p)
        self.ended = p
        self.period = None
        self._short_since = self._ok_since = None

    def count_24h(self, now: float) -> int:
        done = sum(1 for p in self.periods if p.end_at is not None and now - p.end_at <= DAY_S)
        return done + (1 if self.period is not None else 0)

    def export(self, now: float, wall: float) -> list[dict[str, Any]]:
        """The periods to keep over a restart (wall-clock seconds); a running one as ended now."""
        out = []
        periods = list(self.periods) + ([self.period] if self.period is not None else [])
        for p in periods:
            end_at = p.end_at if p.end_at is not None else now
            if now - end_at > DAY_S * 7:
                continue
            # The packs at the start are kept too: the cause (pack_low, pack_imbalance) and the panel's
            # text use them (before, they were empty after a restart).
            item = {k: v for k, v in asdict(p).items() if k not in ("start_at", "end_at", "cap_w", "stuck_at")}
            item["start_wall"] = round(wall - (now - p.start_at), 1)
            item["end_wall"] = round(wall - (now - end_at), 1)
            if p.end is None:
                item["end"] = datetime.fromtimestamp(item["end_wall"], UTC).isoformat(timespec="seconds")
            out.append(item)
        return out

    def restore(self, items: Any, now: float, wall: float) -> None:
        """The periods from ``export`` after a restart, before any new one (bad items are skipped)."""
        if not isinstance(items, list):
            return
        for item in items[-KEEP:]:
            try:
                p = Period(
                    direction=int(item["direction"]),
                    start=str(item["start"]),
                    start_at=now - (wall - float(item["start_wall"])),
                    limit_w=float(item["limit_w"]),
                    soc_start=float(item["soc_start"]),
                    temp_start=tuple(item["temp_start"]),
                    block_temp=tuple(item["block_temp"]),
                    end=str(item["end"]),
                    end_at=now - (wall - float(item["end_wall"])),
                    soc_end=item.get("soc_end"),
                    low_w=float(item["low_w"]),
                    sum_w=float(item["sum_w"]),
                    count=int(item["count"]),
                    temp_max=list(item["temp_max"]),
                    cause=str(item["cause"]),
                    stuck=bool(item.get("stuck", False)),
                    asked_w=item.get("asked_w"),
                    from_standby=bool(item.get("from_standby", False)),
                    packs_start=[dict(x) for x in item.get("packs_start") or [] if isinstance(x, dict)],
                    max_soc=item.get("max_soc"),
                    pv_max_w=float(item.get("pv_max_w") or 0.0),
                    set_limit_w=item.get("set_limit_w"),
                )
            except (KeyError, TypeError, ValueError):
                continue
            self.periods.append(p)

    def view(self, now: float) -> dict[str, Any]:
        return {
            "shortfall_24h": self.count_24h(now),
            "active": None if self.period is None else self.period.as_dict(),
            "periods": [p.as_dict() for p in self.periods],
        }


def sample_from(report: Any, at: float, wall: str, min_soc: float, max_soc: float) -> Sample:
    """A ``Sample`` from a ``SetReport``: the direction from its limits, the measured power on the AC side."""
    if report.output_limit > 0 and report.input_limit <= 0:
        direction, limit, measured = -1, float(report.output_limit), float(report.output_home_power)
    elif report.input_limit > 0 and report.output_limit <= 0:
        direction, limit, measured = 1, float(report.input_limit), float(report.grid_input_power)
    else:
        direction, limit, measured = 0, 0.0, 0.0
    return Sample(
        at=at,
        wall=wall,
        direction=direction,
        limit_w=limit,
        measured_w=max(measured, 0.0),
        soc=float(report.soc),
        min_soc=min_soc,
        max_soc=max_soc,
        inv_temp_c=report.enclosure_temperature,
        pack_temp_c=report.max_pack_temperature,
        excluded=bool(report.calibrating or report.bypass or report.fault),
        pv_w=max(float(report.solar_power or 0.0), 0.0),
        packs=tuple(
            {
                "power_w": round(p.power),
                "state": None if p.state is None else int(p.state),
                "cell_max_v": p.cell_voltage_max,
                "soc": p.soc,
            }
            for p in report.packs
        ),
    )
