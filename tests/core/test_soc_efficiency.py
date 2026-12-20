"""OPDRACHT-planner-rendement-celverlies-en-buiten-banden: the correction from what the SOC does."""

from __future__ import annotations

import pytest

from zephyr_core.soc_efficiency import soc_correction

ETA_IN, ETA_OUT, CAPACITY = 0.9406, 0.9541, 5.76

# The days of a diagnostics (3 sets, 0.8.558), own use (7.8 W) already in ``self_use_kwh``.
CHARGE = {"charged_kwh": 6.06, "delivered_kwh": 0.001, "soc_change_kwh": 5.334, "self_use_kwh": 0.187, "quarters": 96}
DELIVER = {"charged_kwh": 0.029, "delivered_kwh": 4.78, "soc_change_kwh": -5.316, "self_use_kwh": 0.125, "quarters": 96}
MIXED = {"charged_kwh": 3.248, "delivered_kwh": 2.425, "soc_change_kwh": 0.058, "self_use_kwh": 0.187, "quarters": 96}


def _days(*days: dict) -> list[dict]:
    return [{**d, "day": f"2026-12-{10 + i:02d}"} for i, d in enumerate(days)]


def test_three_days_each_way_give_the_correction() -> None:
    result = soc_correction(_days(CHARGE, DELIVER, MIXED, CHARGE, DELIVER, CHARGE, DELIVER), ETA_IN, ETA_OUT, CAPACITY)
    assert result["days_in"] == 3 and result["days_out"] == 3
    assert result["in"] == pytest.approx(0.969, abs=0.002)  # ±3 % less into the battery than η_in says
    assert result["out"] == pytest.approx(0.960, abs=0.002)  # ±4 % more out of it than η_out says
    round_trip = ETA_IN * result["in"] * ETA_OUT * result["out"]
    assert round_trip == pytest.approx(0.835, abs=0.01)  # what the user measured, not 0.897


def test_fewer_than_three_days_no_correction() -> None:
    result = soc_correction(_days(CHARGE, DELIVER, CHARGE, DELIVER), ETA_IN, ETA_OUT, CAPACITY)
    assert result["in"] == 1.0 and result["out"] == 1.0 and result["days_in"] == 2


def test_a_day_within_the_soc_resolution_counts_as_no_loss() -> None:
    """Not left out: keeping only the days that show a loss would bias the correction."""
    exact = {**CHARGE, "soc_change_kwh": 6.06 * ETA_IN - 0.001 / ETA_OUT - 0.187 - 0.05}  # 0.05 kWh < 2 × 1 %
    result = soc_correction(_days(exact, exact, exact), ETA_IN, ETA_OUT, CAPACITY)
    assert result["in"] == 1.0 and result["days_in"] == 3


def test_bounded_and_not_from_the_first_or_short_days() -> None:
    awful = {**CHARGE, "soc_change_kwh": 3.0}
    result = soc_correction(_days(awful, awful, awful, awful), ETA_IN, ETA_OUT, CAPACITY)
    assert result["in"] == 0.85
    short = {**CHARGE, "quarters": 60}
    result = soc_correction(_days(CHARGE, CHARGE, CHARGE, short), ETA_IN, ETA_OUT, CAPACITY, first_day="2026-12-10")
    assert result["days_in"] == 2 and result["in"] == 1.0


def test_an_impossible_day_is_listed_but_not_counted() -> None:
    """OPDRACHT-planner-rendement-splitsing §5: a day with a factor of −0.42 (a counting gap)."""
    broken = {**CHARGE, "soc_change_kwh": -2.6}  # charged 6 kWh, SOC down: (−2.6 + 0.19) / 5.7 = −0.42
    result = soc_correction(_days(broken, CHARGE, CHARGE), ETA_IN, ETA_OUT, CAPACITY)
    assert result["days_in"] == 2 and result["in"] == 1.0
    assert result["days"][0]["ignored"] is True and result["days"][0]["factor"] < 0
