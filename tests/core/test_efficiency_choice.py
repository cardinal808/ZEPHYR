"""Which meter efficiency the planner takes: the rolling window (VOORSTEL-meter-rte-rollend-venster),
only with enough days and energy through it (OPDRACHT-rendement-nieuwe-set-meter-te-weinig-cycli)."""

from __future__ import annotations

import datetime as dt

import pytest

from zephyr_core.set_meter import (
    ALIGN_HOURS,
    DEFAULT_RTE,
    LIVE_MIN_DAYS,
    MeterHour,
    choose_efficiency,
    choose_set_efficiency,
    meter_week,
    meter_window,
)

CAPACITY = 8.6
T0 = dt.datetime(2026, 10, 1, tzinfo=dt.UTC)


def _live(eff: float, in_kwh: float, stored: float, days: int = 60) -> dict:
    return {
        "efficiency_meter": eff,
        "efficiency_meter_ex_standby": eff,
        "efficiency_meter_days": days,
        "meter_in_kwh": in_kwh,
        "stored_kwh": stored,
        "standby_w": 20,
    }


def test_a_new_set_with_little_use_takes_the_learned_one() -> None:
    """The reported case: the set ran 1.5 day: 3.3 kWh in, ΔSoC −90 %: the set's learned value."""
    chosen = choose_efficiency(_live(0.63, 3.3, -7.7, days=8), CAPACITY)
    assert chosen["source"] == "set" and chosen["efficiency"] is None
    assert chosen["why"]["live"] == "too_little_energy"


def test_enough_cycles_count() -> None:
    chosen = choose_efficiency(_live(0.86, 30.0, 1.0), CAPACITY)  # 3.5 cycles
    assert chosen["source"] == "meter" and chosen["efficiency"] == pytest.approx(0.86)
    assert chosen["live_share"] == 1.0 and chosen["standby_w"] == 20


def test_a_big_soc_change_or_an_implausible_value_is_not_used() -> None:
    assert choose_efficiency(_live(0.80, 20.0, 8.0), CAPACITY)["why"]["live"] == "soc_change"
    low = choose_efficiency(_live(0.63, 20.0, 1.0), CAPACITY)  # 2.3 cycles: too few for 63 %
    assert low["efficiency"] is None and low["why"]["live"] == "implausible" and low["source"] == "set"


def test_fewer_than_a_week_is_not_enough() -> None:
    assert LIVE_MIN_DAYS == 7
    assert choose_efficiency(_live(0.86, 30.0, 1.0, days=6), CAPACITY)["why"]["live"] == "too_few_days"


def _day(start: dt.datetime, soc_from: float, soc_to: float) -> list[MeterHour]:
    """A day: charge 4 kWh in the night (SoC up), deliver 3.4 kWh in the evening (SoC down)."""
    hours = []
    for h in range(24):
        soc = soc_from + (soc_to - soc_from) * h / 23
        meter_in = 1.0 if 1 <= h <= 4 else 0.0
        meter_out = 0.85 if 18 <= h <= 21 else 0.0
        hours.append(MeterHour(start=start + dt.timedelta(hours=h), meter_in=meter_in, meter_out=meter_out, soc=soc, set_w=None))
    return hours


def _local_day(moment: dt.datetime) -> dt.date:
    return moment.date()


def test_meter_energy_before_the_first_soc_does_not_count() -> None:
    """A meter older than ZEPHYR: its hours before the first SoC are left out, else the SoC
    correction at the start belongs to another moment than the energy."""
    before = [MeterHour(start=T0 + dt.timedelta(hours=h), meter_in=2.0, meter_out=0.0, soc=None, set_w=None) for h in range(48)]
    days = [h for d in range(10) for h in _day(T0 + dt.timedelta(days=2 + d), 50.0, 50.0)]
    window = meter_window(before + days, CAPACITY, _local_day)
    assert window["meter_in_kwh"] == pytest.approx(40.0) and window["from"] == "2026-10-03"
    assert window["efficiency_meter"] == pytest.approx(0.85, abs=0.01)


def test_the_start_moves_to_the_soc_of_the_end() -> None:
    """The first day starts at 20 % and the window ends at 50 %: the start moves (within
    ALIGN_HOURS) to the hour nearest 50 %, so the SoC correction at the edges is small."""
    first = _day(T0, 20.0, 50.0)
    rest = [h for d in range(1, 12) for h in _day(T0 + dt.timedelta(days=d), 50.0, 50.0)]
    window = meter_window(first + rest, CAPACITY, _local_day)
    assert abs(window["stored_kwh"] or 0.0) < 0.05  # no SoC correction left at the edges
    assert window["meter_in_kwh"] == pytest.approx(11 * 4.0)  # the first night's charging is before the start
    assert ALIGN_HOURS >= 24


# OPDRACHT rendement 21-12: the edges on quiet hours, and one rule per set.


def _cycle_day(start: dt.datetime, soc0: float = 30.0, eff: float = 0.85, cap: float = CAPACITY) -> list[MeterHour]:
    """Charge 4 kWh in the night (4 h), deliver 4 × eff in the evening (4 h); the SoC of an hour
    is its mean, as HA's statistics give it."""
    hours = []
    soc = soc0
    per_charge = 1.0 / cap * 100  # %-points per kWh into the packs (counted at the socket here)
    for h in range(24):
        m_in = 1.0 if 1 <= h <= 4 else 0.0
        m_out = eff if 18 <= h <= 21 else 0.0
        before = soc
        soc += (m_in - m_out / eff) * per_charge * eff**0.5 if (m_in or m_out) else 0.0
        hours.append(MeterHour(start=start + dt.timedelta(hours=h), meter_in=m_in, meter_out=m_out, soc=(before + soc) / 2, set_w=None))
    return hours


def test_an_edge_in_an_hour_of_delivering_does_not_raise_the_efficiency() -> None:
    """The reported +4 % in an hour: the week ended in an hour of delivering, whose mean SoC is
    half an hour of delivering too high. Before 17:00 (quiet) and in the 4th hour of delivering
    (21:00) now give the same; before, 0.841 against 0.862."""
    days = [h for d in range(8) for h in _cycle_day(T0 + dt.timedelta(days=d))]
    quiet = meter_week([h for h in days if h.start <= T0 + dt.timedelta(days=7, hours=17)], CAPACITY, _local_day)
    delivering = meter_week([h for h in days if h.start <= T0 + dt.timedelta(days=7, hours=21)], CAPACITY, _local_day)
    assert delivering["efficiency_meter"] == pytest.approx(quiet["efficiency_meter"], abs=0.002)


def test_a_set_without_a_meter_is_measured_over_its_soc() -> None:
    window = {"efficiency": 0.83, "efficiency_days": 12, "set_in_kwh": 60.0, "set_stored_kwh": 1.0}
    assert choose_set_efficiency(window, CAPACITY) == 0.83
    assert choose_set_efficiency({**window, "efficiency_days": 5}, CAPACITY) is None
    assert choose_set_efficiency({**window, "set_in_kwh": 9.0}, CAPACITY) is None
    assert choose_set_efficiency({**window, "set_stored_kwh": 20.0}, CAPACITY) is None
    assert DEFAULT_RTE == 0.85
