"""Totals over all sets: one virtual battery (SPEC-meerdere-sets §3)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from .models import SetReport

KEEP_OFFLINE_ENERGY_SECONDS: Final = 300.0
"""An offline set keeps counting for SOC and capacity this long (V6)."""


@dataclass(frozen=True, slots=True)
class SetSnapshot:
    """What the totals need from one set."""

    report: SetReport | None
    capacity_kwh: float
    online: bool
    enabled: bool = True
    offline_since: float | None = None
    last_success: float | None = None
    """Monotonic time of the last good report (for the cost log's hold, B44 T0)."""
    own_min_soc: float | None = None
    own_max_soc: float | None = None
    """OPDRACHT-soc-grenzen-per-set: the set's own SOC limits (None: the general one)."""


@dataclass(frozen=True, slots=True)
class Totals:
    """Totals as the planner and the entities see them. None = unknown."""

    soc: float | None
    """Capacity-weighted state of charge in %."""
    capacity_kwh: float | None
    energy_kwh: float | None
    power: float
    """Net battery power of the online sets: + charging, − delivering."""
    charge_power: float
    discharge_power: float
    solar_power: float
    sets_online: int
    sets_configured: int
    pack_power: float = 0.0
    """Net power into the packs (+ charging, − delivering), the same fields as the energy counters:
    with DC solar it charges the packs while ``power`` (the set's AC exchange) stays ~0 (#781)."""


def _counts_for_energy(s: SetSnapshot, now: float) -> bool:
    if not s.enabled or s.report is None or s.capacity_kwh <= 0:
        return False
    if s.online:
        return True
    return s.offline_since is not None and now - s.offline_since <= KEEP_OFFLINE_ENERGY_SECONDS


def compute_totals(sets: Iterable[SetSnapshot], now: float) -> Totals:
    """Combine the sets. Totals are unknown when no set counts (never 0)."""
    sets = list(sets)
    energy_sets = [s for s in sets if _counts_for_energy(s, now)]
    power_sets = [s for s in sets if s.online and s.report is not None]

    capacity = sum(s.capacity_kwh for s in energy_sets)
    if energy_sets and capacity > 0:
        energy = sum(s.capacity_kwh * s.report.soc / 100 for s in energy_sets if s.report is not None)
        soc: float | None = round(100 * energy / capacity, 1)
        capacity_out: float | None = round(capacity, 3)
        energy_out: float | None = round(energy, 3)
    else:
        soc = capacity_out = energy_out = None

    power = sum(s.report.battery_power_ac for s in power_sets if s.report is not None)
    charge = sum(max(s.report.battery_power_ac, 0.0) for s in power_sets if s.report is not None)
    discharge = sum(max(-s.report.battery_power_ac, 0.0) for s in power_sets if s.report is not None)
    solar = sum(s.report.solar_power for s in power_sets if s.report is not None)
    packs = sum(pack_power(s.report) for s in power_sets if s.report is not None)
    return Totals(
        soc=soc,
        capacity_kwh=capacity_out,
        energy_kwh=energy_out,
        power=round(power, 1),
        charge_power=round(charge, 1),
        discharge_power=round(discharge, 1),
        solar_power=round(solar, 1),
        sets_online=len(power_sets),
        sets_configured=len(sets),
        pack_power=round(packs, 1),
    )


def pack_power(report: SetReport) -> float:
    """W into the set's packs (+) or out of them (−): ``outputPackPower`` − ``packInputPower``, the
    fields ``energy_charged`` / ``energy_discharged`` count (issue #781)."""
    return max(report.charge_power_ac, 0.0) - max(report.deliver_power_ac, 0.0)


COST_HOLD_SECONDS: Final = 60.0
"""The cost log keeps counting a set's last power this long after its last good report (B44 HOLD)."""


@dataclass(frozen=True, slots=True)
class CostFlows:
    """Power flows of the sets as the cost log integrates them (B44 T0), W ≥ 0."""

    charge: float
    """Σ ``outputPackPower``: AC power into the batteries."""
    deliver: float
    """Σ ``packInputPower``: AC power out of the batteries."""
    solar: float
    """Σ ``solarInputPower``: the sets' own PV inputs."""
    complete: bool
    """Every enabled set counted (none beyond the hold)."""


def cost_flows(sets: Iterable[SetSnapshot], now: float, hold: float = COST_HOLD_SECONDS) -> CostFlows | None:
    """Battery and set-PV flows for the cost log; None when no set counts.

    Battery energy comes from the pack powers (``outputPackPower`` / ``packInputPower``), not
    from the set's net exchange with the house: that one includes the set's own PV, which
    the cost log counts as solar (otherwise it is counted twice). A set that cannot be read
    keeps its last values for ``hold`` seconds after its last good report.
    """
    enabled = [s for s in sets if s.enabled]
    counted = [s for s in enabled if s.report is not None and (s.online or (s.last_success is not None and now - s.last_success <= hold))]
    if not counted:
        return None
    return CostFlows(
        charge=sum(max(s.report.charge_power_ac, 0.0) for s in counted if s.report is not None),
        deliver=sum(max(s.report.deliver_power_ac, 0.0) for s in counted if s.report is not None),
        solar=sum(max(s.report.solar_power, 0.0) for s in counted if s.report is not None),
        complete=len(counted) == len(enabled),
    )


def planner_limits(sets: Iterable[SetSnapshot], now: float, general_min: float, general_max: float) -> tuple[float, float, float] | None:
    """OPDRACHT-soc-grenzen-per-set §2: the planner's one battery when sets have their own SOC
    limits, as (min %, max %, SOC %) over the counted sets' total capacity, so that its usable
    energy is the sum of ``(max_i − min_i) × cap_i`` and its energy above the floor the sum of
    each set's within its own range. None when no counted set has an own limit (as before)."""
    counted = [s for s in sets if _counts_for_energy(s, now)]
    if not counted or all(s.own_min_soc is None and s.own_max_soc is None for s in counted):
        return None
    total = sum(s.capacity_kwh for s in counted)
    floor_kwh = usable_kwh = energy_kwh = 0.0
    for s in counted:
        assert s.report is not None
        low = max(general_min, s.own_min_soc or 0.0)
        high = max(min(general_max, s.own_max_soc if s.own_max_soc is not None else 100.0), low)
        floor_kwh += low / 100 * s.capacity_kwh
        usable_kwh += (high - low) / 100 * s.capacity_kwh
        energy_kwh += min(max(s.report.soc - low, 0.0), high - low) / 100 * s.capacity_kwh
    low_pct = floor_kwh / total * 100
    return low_pct, low_pct + usable_kwh / total * 100, low_pct + energy_kwh / total * 100


def every_set_full(sets: Iterable[SetSnapshot], full: float) -> bool | None:
    """Whether every online set in use is full: its SOC at ``full`` %, or just under its own maximum
    when that is lower. None without such a set. 27-12: *Force charging* stopped at 99.5 % of the
    sets together while a slower set was still at 99 % (the others full)."""
    counted = [s for s in sets if s.enabled and s.online and s.report is not None and s.capacity_kwh > 0]
    if not counted:
        return None
    return all(
        s.report is not None and s.report.soc >= (full if s.own_max_soc is None else min(full, s.own_max_soc - 0.5)) for s in counted
    )
