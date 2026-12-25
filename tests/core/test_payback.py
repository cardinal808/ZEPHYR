"""Payback time of the battery (experimental)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zephyr_core.payback import MEASURED_DAYS, payback, season_weights

TODAY = date(2026, 12, 24)


def _export(kwh_summer: float, kwh_winter: float) -> dict[date, float]:
    out = {}
    for i in range(365):
        day = TODAY - timedelta(days=365 - i)
        out[day] = kwh_summer if 4 <= day.month <= 9 else kwh_winter
    return out


def test_before_enough_is_measured_the_prognosis_comes_from_last_years_export() -> None:
    """10 kWh export a summer day, 1 kWh a winter day, 5 kWh usable: 5 kWh a summer day can be
    stored, 1 a winter day; × 0.8 efficiency × € 0.20."""
    saved = {TODAY - timedelta(days=i): 0.30 for i in range(10)}
    out = payback(1000.0, TODAY - timedelta(days=9), TODAY, saved, _export(10.0, 1.0), 5.0, 0.8, lambda m: 0.20)
    assert out["basis"] == "export" and out["saved_total_eur"] == pytest.approx(3.0)
    summer_days, winter_days = 183, 182
    expected = (summer_days * 5 + winter_days * 1) * 0.8 * 0.20
    assert out["per_year_eur"] == pytest.approx(expected, rel=0.02)
    assert out["forecast"] == {"kwh": 5.0, "efficiency": 0.8, "export_kwh_year": pytest.approx(1830 + 182, abs=5)}
    left = (1000 - 3.0) / out["per_year_eur"]
    assert out["years"] == pytest.approx(round(9 / 365.25 + left, 1))
    # From the month of the start up to and including December of next year.
    assert out["months"][0]["month"] == "2026-12" and out["months"][-1]["month"] == "2027-12" and len(out["months"]) == 13
    assert all(m["expected"] for m in out["months"])  # December 2026 is the current month
    year_2027 = sum(m["eur"] for m in out["months"] if m["month"].startswith("2027"))
    assert year_2027 == pytest.approx(out["per_year_eur"], abs=0.1)  # a whole coming year = per year


def test_from_sixty_days_on_the_measured_savings_with_the_season() -> None:
    since = TODAY - timedelta(days=MEASURED_DAYS - 1)
    saved = {since + timedelta(days=i): 0.50 for i in range(MEASURED_DAYS)}
    out = payback(500.0, since, TODAY, saved, None, 5.0, 0.8, lambda m: 0.2)
    assert out["basis"] == "measured" and "forecast" not in out
    assert out["per_year_eur"] == pytest.approx(0.50 * 365, rel=0.01)  # flat without export figures
    assert out["saved_total_eur"] == pytest.approx(30.0)
    ready = date.fromisoformat(out["ready_month"] + "-01")
    assert date(2029, 4, 1) <= ready <= date(2029, 8, 1)  # (500 − 30) / 182.5 ≈ 2.6 years from now
    by = {m["month"]: m for m in out["months"]}
    assert out["months"][0]["month"] == "2026-10" and out["months"][-1]["month"] == "2027-12"
    assert by["2026-12"]["expected"] is True and by["2026-12"]["eur"] == pytest.approx(0.50 * 31, rel=0.01)
    assert by["2026-11"]["expected"] is False and by["2026-11"]["eur"] == pytest.approx(0.50 * 30)
    assert by["2026-10"]["expected"] is False and by["2026-10"]["eur"] == pytest.approx(0.50 * 6)  # from 26-10
    assert sum(m["eur"] for m in out["months"] if m["month"].startswith("2027")) == pytest.approx(out["per_year_eur"], abs=0.1)


def test_a_full_year_measured_counts_as_it_is() -> None:
    since = TODAY - timedelta(days=500)
    saved = {since + timedelta(days=i): (1.0 if (since + timedelta(days=i)).month in (6, 7) else 0.2) for i in range(501)}
    out = payback(400.0, since, TODAY, saved, None, 5.0, 0.8, lambda m: 0.2)
    last = sum(v for d, v in saved.items() if d > TODAY - timedelta(days=365))
    assert out["per_year_eur"] == pytest.approx(last, abs=0.01)
    assert out["months"][0]["month"] == "2025-08" and out["months"][-1]["month"] == "2027-12"
    assert sum(m["eur"] for m in out["months"] if m["month"].startswith("2027")) == pytest.approx(last, abs=0.1)
    june_2025 = [m for m in out["months"] if m["month"] == "2025-06"]
    assert june_2025 == []  # before the start: not in the list


def test_the_season_follows_the_export_half_way() -> None:
    weights = season_weights(_export(10.0, 1.0), 5.0)
    assert sum(weights.values()) / 12 == pytest.approx(1.0, abs=0.01)
    assert weights[7] > 1.2 and weights[1] < 0.8 and weights[1] > 0.5
    assert season_weights(None, 5.0) == dict.fromkeys(range(1, 13), 1.0)


def test_without_any_figure_there_is_no_payback_time() -> None:
    out = payback(1000.0, TODAY, TODAY, {}, None, 0.0, 0.8, lambda m: 0.2)
    assert out["per_year_eur"] is None and out["years"] is None and out["ready_month"] is None


def test_the_prognosis_rests_on_the_days_priced_without_net_metering() -> None:
    """Net metering ends: the measured days priced without it give the prognosis; what is saved
    so far, and the past months, stay as measured."""
    since = TODAY - timedelta(days=MEASURED_DAYS - 1)
    saved = {since + timedelta(days=i): 0.50 for i in range(MEASURED_DAYS)}
    without = dict.fromkeys(saved, 0.90)
    out = payback(500.0, since, TODAY, saved, None, 5.0, 0.8, lambda m: 0.2, without)
    assert out["no_net_metering"] is True
    assert out["per_year_eur"] == pytest.approx(0.90 * 365, rel=0.01)
    assert out["saved_total_eur"] == pytest.approx(30.0)
    by = {m["month"]: m for m in out["months"]}
    assert by["2026-11"]["eur"] == pytest.approx(0.50 * 30)
    assert payback(500.0, since, TODAY, saved, None, 5.0, 0.8, lambda m: 0.2)["no_net_metering"] is False
