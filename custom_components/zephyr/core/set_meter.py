"""An own AC meter per set (OPDRACHT-ac-meter-per-set): what goes in and out at the socket.

The set reports its AC power itself (``battery_power_ac``, + charging); a meter in front of it (a smart
plug) shows the real AC, stand-by and the inverter's own use included. This module holds the settings
of such a meter, reads its power with the set's sign, and compares it with the set's report.
Pure: the caller passes the states it read.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final

POWER_MODES: Final = ("none", "signed", "split")
MISMATCH_W: Final = 30.0
"""A difference with the set's report counts from this many W …"""
MISMATCH_PCT: Final = 10.0
"""… and from this share of the larger of the two."""
MISMATCH_FOR_S: Final = 600.0
"""That long without a break: ``set_meter_mismatch``."""
IDLE_W: Final = 50.0
"""Below this the set does nothing to compare (both sides)."""
POWER_UNITS: Final = {"W": 1.0, "kW": 1000.0}
ENERGY_UNITS: Final = {"kWh": 1.0, "Wh": 0.001, "MWh": 1000.0}


@dataclass(frozen=True, slots=True)
class MeterConfig:
    """The meter of one set, as stored in the set's subentry (``meter``)."""

    power_mode: str = "none"
    power_entity: str | None = None
    power_in_entity: str | None = None
    power_out_entity: str | None = None
    invert: bool = False
    energy_in_entity: str | None = None
    energy_out_entity: str | None = None
    soc_entity: str | None = None

    @classmethod
    def from_data(cls, data: Mapping[str, Any] | None) -> MeterConfig | None:
        if not data:
            return None
        mode = str(data.get("power_mode") or "none")
        cfg = cls(
            power_mode=mode if mode in POWER_MODES else "none",
            power_entity=data.get("power_entity") or None,
            power_in_entity=data.get("power_in_entity") or None,
            power_out_entity=data.get("power_out_entity") or None,
            invert=bool(data.get("invert", False)),
            energy_in_entity=data.get("energy_in_entity") or None,
            energy_out_entity=data.get("energy_out_entity") or None,
            soc_entity=data.get("soc_entity") or None,
        )
        return cfg if cfg.has_power or cfg.has_energy else None

    def as_data(self) -> dict[str, Any]:
        return {
            "power_mode": self.power_mode,
            "power_entity": self.power_entity if self.power_mode == "signed" else None,
            "power_in_entity": self.power_in_entity if self.power_mode == "split" else None,
            "power_out_entity": self.power_out_entity if self.power_mode == "split" else None,
            "invert": self.invert if self.power_mode == "signed" else False,
            "energy_in_entity": self.energy_in_entity,
            "energy_out_entity": self.energy_out_entity,
            "soc_entity": self.soc_entity,
        }

    @property
    def has_power(self) -> bool:
        if self.power_mode == "signed":
            return self.power_entity is not None
        if self.power_mode == "split":
            return self.power_in_entity is not None and self.power_out_entity is not None
        return False

    @property
    def has_energy(self) -> bool:
        return self.energy_in_entity is not None and self.energy_out_entity is not None

    def diagnostics(self) -> dict[str, Any]:
        """B18: no entity names."""
        return {
            "power_mode": self.power_mode if self.has_power else "none",
            "has_energy": self.has_energy,
            "has_soc": self.soc_entity is not None,
        }


@dataclass(frozen=True, slots=True)
class Reading:
    """One sensor state as the caller read it."""

    value: float | None
    unit: str | None = None
    state_class: str | None = None


def _power_issue(reading: Reading | None) -> str | None:
    if reading is None or reading.value is None:
        return "unavailable"
    if reading.unit not in POWER_UNITS:
        return "unit"
    if reading.state_class not in (None, "measurement"):
        return "state_class"
    return None


def energy_issue(reading: Reading | None) -> str | None:
    """``unavailable``, ``unit`` or ``state_class`` of an energy counter; None when it is usable."""
    if reading is None or reading.value is None:
        return "unavailable"
    if reading.unit not in ENERGY_UNITS:
        return "unit"
    if reading.state_class not in ("total_increasing", "total"):
        return "state_class"
    return None


def meter_power(cfg: MeterConfig, read: Mapping[str, Reading]) -> tuple[float | None, str | None]:
    """(W with the set's sign: + charging, issue) of the meter; (None, issue) when it cannot be read."""
    if cfg.power_mode == "signed" and cfg.power_entity:
        reading = read.get(cfg.power_entity)
        issue = _power_issue(reading)
        if issue or reading is None or reading.value is None:
            return None, issue
        watts = reading.value * POWER_UNITS[str(reading.unit)]
        return (-watts if cfg.invert else watts), None
    if cfg.power_mode == "split" and cfg.power_in_entity and cfg.power_out_entity:
        parts = []
        for entity in (cfg.power_in_entity, cfg.power_out_entity):
            reading = read.get(entity)
            issue = _power_issue(reading)
            if issue or reading is None or reading.value is None:
                return None, issue
            parts.append(abs(reading.value) * POWER_UNITS[str(reading.unit)])
        return parts[0] - parts[1], None
    return None, None


def mismatch(meter_w: float, set_w: float) -> bool:
    """Too far apart: more than ``MISMATCH_W`` and more than ``MISMATCH_PCT`` of the larger one."""
    diff = abs(meter_w - set_w)
    return diff > MISMATCH_W and diff > MISMATCH_PCT / 100 * max(abs(meter_w), abs(set_w))


def power_check(meter_w: float | None, issue: str | None, set_w: float | None, mismatch_since: float | None, now: float) -> dict[str, Any]:
    """The line under the power field: ``issue`` is ``unavailable``, ``unit``, ``state_class``,
    ``idle`` (nothing to compare), ``sign`` (charging shows as delivering), ``mismatch``
    (too far apart for ``MISMATCH_FOR_S``) or None."""
    out: dict[str, Any] = {
        "ok": False,
        "meter_w": None if meter_w is None else round(meter_w),
        "set_w": None if set_w is None else round(set_w),
        "diff_pct": None,
        "issue": issue,
    }
    if issue or meter_w is None:
        out["issue"] = issue or "unavailable"
        return out
    if set_w is None or (abs(set_w) < IDLE_W and abs(meter_w) < IDLE_W):
        out["issue"] = "idle" if set_w is not None else "unavailable"
        out["ok"] = set_w is not None
        return out
    big = max(abs(meter_w), abs(set_w))
    out["diff_pct"] = round(abs(meter_w - set_w) / big * 100) if big > 0 else 0
    if abs(set_w) >= IDLE_W and abs(meter_w) >= IDLE_W and (meter_w > 0) != (set_w > 0):
        out["issue"] = "sign"
        return out
    if mismatch_since is not None and now - mismatch_since >= MISMATCH_FOR_S:
        out["issue"] = "mismatch"
        return out
    out["ok"] = True
    return out


class MismatchWatch:
    """Since when the meter and the set's report are too far apart (``set_meter_mismatch``)."""

    __slots__ = ("diff_w", "reported", "since")

    def __init__(self) -> None:
        self.since: float | None = None
        self.reported = False
        self.diff_w = 0.0

    def update(self, meter_w: float | None, set_w: float | None, now: float) -> bool:
        """True once when the mismatch has lasted ``MISMATCH_FOR_S`` (to log it)."""
        if meter_w is None or set_w is None or (abs(meter_w) < IDLE_W and abs(set_w) < IDLE_W) or not mismatch(meter_w, set_w):
            self.since = None
            self.reported = False
            return False
        self.diff_w = meter_w - set_w
        if self.since is None:
            self.since = now
        if not self.reported and now - self.since >= MISMATCH_FOR_S:
            self.reported = True
            return True
        return False


LIVE_MIN_DAYS: Final = 7
"""The live efficiency from the meter goes to the planner (above a history) from this many days."""
MIN_METER_KWH: Final = 2.0
"""Below this much energy in (after the change in storage) the efficiency says nothing."""
STANDBY_SET_W: Final = 10.0
"""An hour in which the set moved less than this (mean W) is a rest hour: what the meter counts is stand-by."""
STANDBY_HOURS: Final = 6


@dataclass(frozen=True, slots=True)
class MeterHour:
    """One hour of a set from HA's statistics: the meter's counters (kWh) and the set's own sensors."""

    start: Any
    meter_in: float | None = None
    meter_out: float | None = None
    soc: float | None = None
    """The set's SoC (mean of the hour, %)."""
    set_w: float | None = None
    """The set's own AC power (mean of the hour, + charging)."""


def round_trip(in_kwh: float, out_kwh: float, soc_first: float | None, soc_last: float | None, capacity_kwh: float | None) -> float | None:
    """Out ÷ (in − what stayed in the battery); None when too little went in or the result is not a
    round trip (a gap in the data)."""
    if soc_first is None or soc_last is None or not capacity_kwh:
        return None
    used_in = in_kwh - (soc_last - soc_first) / 100 * capacity_kwh
    if used_in < MIN_METER_KWH or out_kwh <= 0:
        return None
    value = out_kwh / used_in
    return round(value, 3) if 0.5 <= value <= 0.98 else None


QUIET_KWH: Final = 0.05
"""kWh through the meter in an hour below which the battery stood still: its mean SoC is the SoC
at the start and at the end of that hour."""
EDGE_HOURS: Final = 6
"""How far an edge of a week or window may move to a quiet hour: a few hours, so little of the
energy through the set is left out (a day's charging and delivering leaves quiet hours between)."""


QUIET_W: Final = 50.0
"""Without a meter: the set's mean power in an hour below which it stood still."""


def _measured(h: MeterHour) -> bool:
    """The hour has a SoC and the energy through the set: from its meter, else its power."""
    return h.soc is not None and ((h.meter_in is not None and h.meter_out is not None) or h.set_w is not None)


def _quiet(h: MeterHour) -> bool:
    if h.soc is None:
        return False
    if h.meter_in is not None and h.meter_out is not None:
        return h.meter_in + h.meter_out <= QUIET_KWH
    return h.set_w is not None and abs(h.set_w) <= QUIET_W


def quiet_span(hours: list[MeterHour]) -> list[MeterHour]:
    """The hours from the first quiet hour (within ``EDGE_HOURS`` of the start) to the last one
    (within ``EDGE_HOURS`` of the end). The SoC of an hour is its mean while the meter counts the
    whole hour: an edge in an hour of delivering put the SoC half an hour's delivering too high
    (a week 4 %-points up after one evening hour). An edge without a quiet hour stays."""
    both = [h for h in hours if _measured(h)]
    if not both:
        return hours
    start, end = both[0].start, both[-1].start
    edge = timedelta(hours=EDGE_HOURS)
    head = [h for h in both if _quiet(h) and h.start - start <= edge]
    tail = [h for h in both if _quiet(h) and end - h.start <= edge]
    a = head[0].start if head else start
    b = tail[-1].start if tail else end
    if b <= a:
        return hours
    return [h for h in hours if a <= h.start <= b]


def meter_week(hours: list[MeterHour], capacity_kwh: float | None, day_of: Any) -> dict[str, Any]:
    """OPDRACHT-ac-meter-per-set §C for one set: the efficiency from the meter (``efficiency_meter``,
    its ``days``), from the set's own report (``efficiency``) and the stand-by from the meter
    (``standby_w``, the mean of the rest hours). ``day_of`` turns an hour's start into its local day.
    Also the sums, so the caller can add sets up (*Samen*). The meter's edges are quiet hours
    (:func:`quiet_span`)."""
    edged = quiet_span(hours)
    metered = [h for h in edged if h.meter_in is not None and h.meter_out is not None]
    socs = [h for h in edged if h.soc is not None]
    soc_first = socs[0].soc if socs else None
    soc_last = socs[-1].soc if socs else None
    meter_in = sum(h.meter_in or 0.0 for h in metered)
    meter_out = sum(h.meter_out or 0.0 for h in metered)
    eff_meter = round_trip(meter_in, meter_out, soc_first, soc_last, capacity_kwh) if metered else None
    reported = [h for h in hours if h.set_w is not None]
    set_in = sum(max(h.set_w or 0.0, 0.0) for h in reported) / 1000
    set_out = sum(max(-(h.set_w or 0.0), 0.0) for h in reported) / 1000
    # The SoC at the ends of the hours the set's power covers, not of the whole week: a power sensor
    # that was off (one set) or gone (0.8.671) covers only the last part (CHECK rendement-set-leeg).
    covered = [h for h in socs if reported and reported[0].start <= h.start <= reported[-1].start]
    eff_set = round_trip(set_in, set_out, covered[0].soc, covered[-1].soc, capacity_kwh) if covered else None
    set_days = (day_of(covered[-1].start) - day_of(covered[0].start)).days + 1 if covered and eff_set is not None else None
    rest = [h for h in metered if h.set_w is not None and abs(h.set_w) < STANDBY_SET_W]
    standby = None
    if len(rest) >= STANDBY_HOURS:
        standby = round(max(sum((h.meter_in or 0.0) - (h.meter_out or 0.0) for h in rest) / len(rest) * 1000, 0.0))
    days = None
    if eff_meter is not None and metered:
        days = (day_of(metered[-1].start) - day_of(metered[0].start)).days + 1
    ex_standby = None
    if eff_meter is not None and standby is not None and soc_first is not None and soc_last is not None and capacity_kwh:
        # For the planner: the stand-by of every hour out of the energy in (it has it apart, as drain).
        ex_standby = round_trip(meter_in - standby / 1000 * len(metered), meter_out, soc_first, soc_last, capacity_kwh)
    return {
        "efficiency": eff_set,
        "efficiency_meter": eff_meter,
        "efficiency_meter_days": days,
        "standby_w": standby,
        "efficiency_meter_ex_standby": ex_standby,
        "efficiency_days": set_days,
        "set_in_kwh": round(set_in, 3),
        "set_stored_kwh": None
        if not covered or not capacity_kwh
        else round(((covered[-1].soc or 0.0) - (covered[0].soc or 0.0)) / 100 * capacity_kwh, 3),
        "meter_in_kwh": round(meter_in, 3),
        "meter_out_kwh": round(meter_out, 3),
        "stored_kwh": None
        if soc_first is None or soc_last is None or not capacity_kwh
        else round((soc_last - soc_first) / 100 * capacity_kwh, 3),
    }


WINDOW_DAYS: Final = 60
"""VOORSTEL-meter-rte-rollend-venster: the planner's meter efficiency over the last this many days,
worked out each night (it replaces the meter week plus a history read once)."""
ALIGN_HOURS: Final = 48
"""The window's start may move this far to an hour whose SoC is nearest the end's: a smaller SoC
correction at the edges, which matters in the first weeks."""


def meter_window(hours: list[MeterHour], capacity_kwh: float | None, day_of: Any) -> dict[str, Any]:
    """:func:`meter_week` over a rolling window: only the hours between the first and the last hour
    with a SoC and the energy through the set (a meter older than ZEPHYR has energy before the
    first SoC; without a meter the set's own power), the end on a quiet hour, the start
    moved within ``ALIGN_HOURS`` to the SoC nearest the end's. Adds ``from`` / ``to`` (local days)."""
    both = [h for h in hours if _measured(h)]
    if not both:
        return {**meter_week([], capacity_kwh, day_of), "from": None, "to": None}
    first, last = both[0], both[-1]
    quiet_end = [h for h in both if _quiet(h) and last.start - h.start <= timedelta(hours=EDGE_HOURS)]
    if quiet_end:
        last = quiet_end[-1]  # the SoC at the end is the mean of a quiet hour
    span_h = (last.start - first.start).total_seconds() / 3600
    end_soc = last.soc or 0.0
    if span_h >= (LIVE_MIN_DAYS * 24 + ALIGN_HOURS):
        near = [h for h in both if (h.start - first.start).total_seconds() <= ALIGN_HOURS * 3600]
        quiet = [h for h in near if _quiet(h)] or near
        first = min(quiet, key=lambda h: (abs((h.soc or 0.0) - end_soc), h.start))
    inside = [h for h in hours if first.start <= h.start <= last.start]
    result = meter_week(inside, capacity_kwh, day_of)
    return {**result, "from": day_of(first.start).isoformat(), "to": day_of(last.start).isoformat()}


def meter_together(sets: list[dict[str, Any]]) -> float | None:
    """*Samen*: the meter efficiency over the sets with a meter (their sums, not a mean of ratios)."""
    usable = [s for s in sets if s.get("efficiency_meter") is not None and s.get("stored_kwh") is not None]
    if not usable:
        return None
    used_in = sum(s["meter_in_kwh"] - s["stored_kwh"] for s in usable)
    out = sum(s["meter_out_kwh"] for s in usable)
    if used_in < MIN_METER_KWH or out <= 0:
        return None
    value = out / used_in
    return round(value, 3) if 0.5 <= value <= 0.98 else None


HISTORY_DAYS: Final = 90
HISTORY_MIN_DAYS: Final = 7
PERIOD_MIN_H: Final = 24
"""A period with the same SoC at both ends lasts at least this long (one charge and delivery)."""
SAME_SOC: Final = 1.0
"""Percent points: the same SoC."""
TOTAL_MIN_KWH: Final = 10.0
"""Without SoC: at least this much in over the whole history for an approximation."""
STANDBY_MIN_HOURS: Final = 24


def _standby(hours: list[MeterHour]) -> float | None:
    """W the meter counts while the set rests: from the set's own power, else from the hours with a
    little in and nothing out."""
    if any(h.set_w is not None for h in hours):
        rest = [h for h in hours if h.set_w is not None and abs(h.set_w) < STANDBY_SET_W]
    else:
        rest = [h for h in hours if (h.meter_out or 0.0) <= 0.0 and 0.0 < (h.meter_in or 0.0) < 0.05]
    if len(rest) < STANDBY_MIN_HOURS:
        return None
    return max(sum((h.meter_in or 0.0) - (h.meter_out or 0.0) for h in rest) / len(rest) * 1000, 0.0)


def _periods(hours: list[MeterHour]) -> list[tuple[int, int]]:
    """Index pairs (start, end) of periods of at least ``PERIOD_MIN_H`` hours with the same SoC at
    both ends and enough energy through it; greedy from the start, without overlap."""
    out: list[tuple[int, int]] = []
    i = 0
    n = len(hours)
    while i < n:
        first = hours[i]
        if first.soc is None:
            i += 1
            continue
        found = None
        in_kwh = 0.0
        for j in range(i + 1, n):
            in_kwh += hours[j].meter_in or 0.0
            later = hours[j]
            if later.soc is None or (later.start - first.start).total_seconds() < PERIOD_MIN_H * 3600:
                continue
            if abs(later.soc - first.soc) <= SAME_SOC and in_kwh >= MIN_METER_KWH:
                found = j
                break
        if found is None:
            i += 1
            continue
        out.append((i, found))
        i = found
    return out


def history_result(hours: list[MeterHour], month_of: Any) -> dict[str, Any]:
    """OPDRACHT-ac-meter-per-set §B: the efficiency from the meter's history.

    With the SoC: over periods with the same SoC at both ends (``same_soc``), weighted by energy, with
    the spread of the periods and per month (by a period's end). Without enough of those: the whole
    history as an approximation (``total``). ``efficiency`` is what it costs at the socket (stand-by
    included); ``efficiency_ex_standby`` takes the stand-by out, for the planner (it has the stand-by
    apart, as ``drain_kw``)."""
    metered = sorted((h for h in hours if h.meter_in is not None and h.meter_out is not None), key=lambda h: h.start)
    base: dict[str, Any] = {"state": "error", "error": None, "days": None, "efficiency": None, "spread": None, "periods": 0}
    base |= {"method": None, "standby_w": None, "months": [], "efficiency_ex_standby": None}
    if not metered:
        return base | {"error": "no_statistics"}
    days = (metered[-1].start - metered[0].start).days + 1
    base["days"] = days
    base["from"], base["to"] = metered[0].start.date().isoformat(), metered[-1].start.date().isoformat()
    if days < HISTORY_MIN_DAYS:
        return base | {"error": "too_short"}
    standby = _standby(metered)
    periods = [(a, b) for a, b in _periods(metered) if 0.5 <= _ratio(metered[a + 1 : b + 1]) <= 0.98]
    if periods:
        parts = [metered[a + 1 : b + 1] for a, b in periods]
        method = "same_soc"
    else:
        total_in = sum(h.meter_in or 0.0 for h in metered)
        if total_in < TOTAL_MIN_KWH or not 0.5 <= _ratio(metered) <= 0.98:
            return base | {"error": "too_short", "standby_w": None if standby is None else round(standby)}
        parts = [metered]
        method = "total"
    in_kwh = sum(h.meter_in or 0.0 for part in parts for h in part)
    out_kwh = sum(h.meter_out or 0.0 for part in parts for h in part)
    efficiency = out_kwh / in_kwh
    ratios = [_ratio(part) for part in parts]
    months: dict[str, list[float]] = {}
    for part in parts:
        box = months.setdefault(month_of(part[-1].start), [0.0, 0.0])
        box[0] += sum(h.meter_in or 0.0 for h in part)
        box[1] += sum(h.meter_out or 0.0 for h in part)
    ex = None
    if standby is not None:
        hours_in = sum(len(part) for part in parts)
        conversion_in = in_kwh - standby / 1000 * hours_in
        if conversion_in > 0:
            ex = round(min(out_kwh / conversion_in, 0.98), 3)
    return base | {
        "state": "done",
        "efficiency": round(efficiency, 3),
        "spread": [round(min(ratios), 3), round(max(ratios), 3)] if method == "same_soc" else None,
        "periods": len(parts) if method == "same_soc" else 0,
        "method": method,
        "standby_w": None if standby is None else round(standby),
        "months": [{"month": m, "efficiency": round(v[1] / v[0], 3)} for m, v in sorted(months.items()) if v[0] > 0],
        "efficiency_ex_standby": ex,
        "in_kwh": round(in_kwh, 3),
    }


LIVE_MIN_KWH: Final = 10.0
LIVE_MIN_CYCLES: Final = 2.0
"""OPDRACHT-rendement-nieuwe-set §3.1: the live meter efficiency counts from this much energy in
(and at least this many times the capacity) in its window."""
LIVE_MAX_STORED: Final = 0.25
"""… and when what stayed in the battery (ΔSoC × capacity) is at most this share of the energy in."""
PLAUSIBLE: Final = (0.70, 0.97)
"""§3.3: a round trip outside this from little data (fewer than ``PLAUSIBLE_CYCLES``) is not used."""
PLAUSIBLE_CYCLES: Final = 3.0


def choose_efficiency(live: dict[str, Any], capacity_kwh: float) -> dict[str, Any]:
    """§3.1–3.3: the round trip (without stand-by) and stand-by the planner takes for one set from the
    meter's rolling window (VOORSTEL-meter-rte-rollend-venster), only with enough days and energy
    through it. ``efficiency`` None when it does not count; ``why.live`` says why."""
    why: dict[str, str] = {}
    candidates: list[tuple[float, float, float | None, str]] = []  # (efficiency, kWh, stand-by, name)
    live_eff = live.get("efficiency_meter_ex_standby") or live.get("efficiency_meter")
    live_in = float(live.get("meter_in_kwh") or 0.0)
    stored = abs(float(live.get("stored_kwh") or 0.0))
    if live_eff is None or (live.get("efficiency_meter_days") or 0) < LIVE_MIN_DAYS:
        why["live"] = "too_few_days"
    elif live_in < max(LIVE_MIN_KWH, LIVE_MIN_CYCLES * capacity_kwh):
        why["live"] = "too_little_energy"
    elif stored > LIVE_MAX_STORED * live_in:
        why["live"] = "soc_change"
    elif not _plausible(float(live_eff), live_in, capacity_kwh):
        why["live"] = "implausible"
    else:
        why["live"] = "used"
        candidates.append((float(live_eff), live_in, live.get("standby_w"), "meter"))
    if not candidates:
        return {"efficiency": None, "standby_w": None, "source": "set", "why": why, "live_in_kwh": round(live_in, 2)}
    weight = sum(c[1] for c in candidates)
    efficiency = sum(c[0] * c[1] for c in candidates) / weight
    standby = next((c[2] for c in sorted(candidates, key=lambda c: -c[1]) if c[2] is not None), None)
    source = candidates[0][3]
    shares = {"live_share": 1.0}
    return {
        **shares,
        "efficiency": round(efficiency, 4),
        "standby_w": standby,
        "source": source,
        "why": why,
        "live_in_kwh": round(live_in, 2),
    }


DEFAULT_RTE: Final = 0.85
"""The round trip the planner takes for a set without enough measured: the sets' own reports per
power band overestimate it (93 % reported against 81 % at the socket, 90 % against 83 % over the
SoC), so a fixed, careful value until the set is measured."""


def choose_set_efficiency(window: Mapping[str, Any], capacity_kwh: float) -> float | None:
    """A set without a meter: its round trip measured from its own power over the SoC in the rolling
    window, with the same rules as the meter (a week, energy through it, a small SoC change,
    plausible); None: not enough yet."""
    eff = window.get("efficiency")
    set_in = float(window.get("set_in_kwh") or 0.0)
    stored = abs(float(window.get("set_stored_kwh") or 0.0))
    if eff is None or (window.get("efficiency_days") or 0) < LIVE_MIN_DAYS:
        return None
    if set_in < max(LIVE_MIN_KWH, LIVE_MIN_CYCLES * capacity_kwh) or stored > LIVE_MAX_STORED * set_in:
        return None
    if not _plausible(float(eff), set_in, capacity_kwh):
        return None
    return float(eff)


def _plausible(efficiency: float, in_kwh: float, capacity_kwh: float) -> bool:
    cycles = in_kwh / capacity_kwh if capacity_kwh > 0 else 0.0
    return cycles >= PLAUSIBLE_CYCLES or PLAUSIBLE[0] <= efficiency <= PLAUSIBLE[1]


def _ratio(part: list[MeterHour]) -> float:
    in_kwh = sum(h.meter_in or 0.0 for h in part)
    return sum(h.meter_out or 0.0 for h in part) / in_kwh if in_kwh > 0 else 0.0


SPLIT_RATIO: Final = (0.95, 1.05)
"""OPDRACHT-planner-rendement-splitsing: the meter measures only the round trip; its split over charging
and delivering follows the learned ``in / out`` only within this range, else half and half (a learned
delivering near 100 % is a reporting error, not physics)."""
ETA_MAX: Final = 0.98
"""Neither side above this; the other side then carries the rest, so in × out stays the round trip."""


def split_ratio(learned_in: float, learned_out: float) -> float:
    """The ``in / out`` ratio the round trip is split with: the learned one when plausible, else 1."""
    ratio = learned_in / learned_out if learned_out > 0 else 1.0
    return ratio if SPLIT_RATIO[0] <= ratio <= SPLIT_RATIO[1] else 1.0


def planner_etas(learned_in: float, learned_out: float, round_trip_eff: float) -> tuple[float, float]:
    """A round trip for the planner split like the learned one (within ``SPLIT_RATIO``); a side above
    ``ETA_MAX`` is set to it and the other carries the rest, so in × out is the round trip."""
    ratio = split_ratio(learned_in, learned_out)
    eta_in = (round_trip_eff * ratio) ** 0.5
    eta_out = (round_trip_eff / ratio) ** 0.5
    if eta_in > ETA_MAX:
        eta_in, eta_out = ETA_MAX, min(round_trip_eff / ETA_MAX, ETA_MAX)
    elif eta_out > ETA_MAX:
        eta_in, eta_out = min(round_trip_eff / ETA_MAX, ETA_MAX), ETA_MAX
    return round(eta_in, 4), round(eta_out, 4)
