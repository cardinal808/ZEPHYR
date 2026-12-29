"""Expected energy bill (OPDRACHT-energierekening)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zephyr_core.bill import bill
from zephyr_core.costs import Summary, Tariffs, summarize

T = Tariffs()


def _days(first: date, last: date, cost: float = 2.0, no_battery: float = 2.5) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    d = first
    while d <= last:
        out[d.isoformat()] = {
            "quarters": 96,
            "priced": 96,
            "cost": cost,
            "cost_no_battery": no_battery,
            "import_kwh": 8.0,
            "export_kwh": 1.0,
            "fixed": 1.0,
        }
        d += timedelta(days=1)
    return out


def _bill(days: dict[str, dict[str, float]], today: date, fixed: float, advance: float | None = None, share: float = 0.5) -> dict:
    month = summarize(days, today.replace(day=1), today, T)
    year = summarize(days, today.replace(month=1, day=1), today, T)
    return bill(days, today, share, month, year, fixed, advance)


def test_expectation_with_fixed_costs() -> None:
    today = date(2026, 12, 15)
    days = _days(date(2026, 11, 20), today - timedelta(days=1))
    days[today.isoformat()] = {**days[(today - timedelta(days=1)).isoformat()], "quarters": 48, "cost": 1.0, "cost_no_battery": 1.25}
    b = _bill(days, today, fixed=30.0, advance=160.0)
    assert (b["days_in_month"], b["days_passed"], b["days_left"]) == (31, 14, 17)
    assert b["cost_so_far"] == pytest.approx(14 * 2.0 + 1.0)
    assert b["mean_day_cost"] == pytest.approx(2.0) and b["mean_days"] == 7
    # Rest: 17 days with today, of which half has passed (and is in the cost so far).
    assert b["rest"] == pytest.approx(2.0 * 16.5)
    assert b["expected"] == pytest.approx(29.0 + 33.0 + 30.0)
    assert b["expected_no_battery"] == pytest.approx(14 * 2.5 + 1.25 + 2.5 * 16.5 + 30.0)
    assert b["advance_month"] == 160.0
    assert b["expected_no_solar"] is None and b["cost_no_solar_so_far"] is None


def test_no_expectation_without_fixed_costs() -> None:
    today = date(2026, 12, 15)
    b = _bill(_days(date(2026, 12, 1), today), today, fixed=0.0, advance=0.0)
    assert b["expected"] is None and b["fixed_month"] is None
    assert b["cost_so_far"] is not None and b["rest"] is not None
    assert b["advance_month"] is None
    assert b["year"]["total"] is None and b["year"]["cost"] is not None


def test_no_expectation_in_the_first_days() -> None:
    today = date(2026, 12, 3)
    b = _bill(_days(date(2026, 11, 1), today), today, fixed=30.0)
    assert b["days_passed"] == 2 and b["expected"] is None
    later = _bill(_days(date(2026, 11, 1), date(2026, 12, 4)), date(2026, 12, 4), fixed=30.0)
    assert later["expected"] is not None


def test_mean_over_fewer_days_at_the_start_of_the_data() -> None:
    today = date(2026, 12, 10)
    days = _days(date(2026, 12, 6), today)
    b = _bill(days, today, fixed=30.0)
    assert b["mean_days"] == 4


def test_year_from_the_first_day_with_data() -> None:
    today = date(2026, 12, 10)
    days = _days(date(2026, 11, 26), today)
    b = _bill(days, today, fixed=30.0)
    assert b["year"]["since"] == "2026-11-26"
    n = len(days)
    assert b["year"]["fixed"] == pytest.approx(n * 1.0)
    assert b["year"]["total"] == pytest.approx(b["year"]["cost"] + n * 1.0)
    assert isinstance(Summary(), Summary)


def test_the_solar_bonus_is_shown_apart() -> None:
    """VERZOEK-zephyr-kern-0.14-zonnebonus: the bonus in the costs, apart (settled on the annual bill)."""
    today = date(2027, 1, 15)
    days = _days(date(2027, 1, 1), today)
    for v in days.values():
        v["solar_bonus_value"] = 0.25
    b = _bill(days, today, fixed=30.0)
    assert b["solar_bonus_month"] == pytest.approx(15 * 0.25) and b["solar_bonus_year"] == pytest.approx(15 * 0.25)


def test_the_fixed_contract_to_compare_with() -> None:
    """#886: the month expected under the fixed contract (with its own fixed costs) and the year;
    nothing while a quarter of the month misses the comparison."""
    today = date(2026, 12, 15)
    days = _days(date(2026, 11, 20), today - timedelta(days=1))
    for d in days.values():
        d.update({"compare_priced": 96, "cost_compare": 3.0, "fixed_compare": 1.5})
    month = summarize(days, today.replace(day=1), today, T)
    year = summarize(days, today.replace(month=1, day=1), today, T)
    b = bill(days, today, 0.0, month, year, 30.0, None, None, 45.0)
    assert b["cost_compare_so_far"] == pytest.approx(14 * 3.0)
    assert b["expected_compare"] == pytest.approx(14 * 3.0 + 3.0 * 17 + 45.0)
    assert b["fixed_month_compare"] == 45.0
    assert b["year"]["total_compare"] == pytest.approx(len(days) * (3.0 + 1.5))
    days[(today - timedelta(days=2)).isoformat()]["compare_priced"] = 90
    month = summarize(days, today.replace(day=1), today, T)
    year = summarize(days, today.replace(month=1, day=1), today, T)
    b = bill(days, today, 0.0, month, year, 30.0, None, None, 45.0)
    assert b["expected_compare"] is None and b["cost_compare_so_far"] is None and b["year"]["total_compare"] is None
    assert bill(days, today, 0.0, month, year, 30.0, None)["fixed_month_compare"] is None
