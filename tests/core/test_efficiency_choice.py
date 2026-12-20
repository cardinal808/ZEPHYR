"""OPDRACHT-rendement-nieuwe-set-meter-te-weinig-cycli: which meter efficiency the planner takes."""

from __future__ import annotations

import pytest

from zephyr_core.set_meter import choose_efficiency

HISTORY = {"in_use": True, "state": "done", "efficiency": 0.84, "efficiency_ex_standby": 0.86, "standby_w": 18, "in_kwh": 120.0}
CAPACITY = 8.6


def _live(eff: float, in_kwh: float, stored: float, days: int = 7) -> dict:
    return {
        "efficiency_meter": eff,
        "efficiency_meter_ex_standby": eff,
        "efficiency_meter_days": days,
        "meter_in_kwh": in_kwh,
        "stored_kwh": stored,
        "standby_w": 20,
    }


def test_a_new_set_with_a_week_of_little_use_takes_the_history() -> None:
    """The reported case: the meter has months, the set ran 1.5 day: 3.3 kWh in, ΔSoC −90 %."""
    chosen = choose_efficiency(_live(0.63, 3.3, -7.7), HISTORY, CAPACITY)
    assert chosen["source"] == "history" and chosen["efficiency"] == pytest.approx(0.86)
    assert chosen["why"]["live"] == "too_little_energy"


def test_enough_cycles_live_and_history_are_weighted_by_energy() -> None:
    chosen = choose_efficiency(_live(0.88, 30.0, 1.0), HISTORY, CAPACITY)  # 3.5 cycles
    assert chosen["source"] == "meter+history"
    assert chosen["efficiency"] == pytest.approx((0.88 * 30 + 0.86 * 120) / 150, abs=1e-4)
    assert chosen["live_share"] == 0.2 and chosen["history_share"] == 0.8  # 30 vs 120 kWh
    alone = choose_efficiency(_live(0.86, 30.0, 1.0), {}, CAPACITY)
    assert alone["source"] == "meter" and alone["efficiency"] == pytest.approx(0.86)


def test_a_big_soc_change_or_an_implausible_value_is_not_used() -> None:
    assert choose_efficiency(_live(0.80, 20.0, 8.0), {}, CAPACITY)["why"]["live"] == "soc_change"
    low = choose_efficiency(_live(0.63, 20.0, 1.0), {}, CAPACITY)  # 2.3 cycles: too few for 63 %
    assert low["efficiency"] is None and low["why"]["live"] == "implausible" and low["source"] == "set"


def test_a_few_days_are_not_enough() -> None:
    assert choose_efficiency(_live(0.86, 30.0, 1.0, days=3), {}, CAPACITY)["why"]["live"] == "too_few_days"
