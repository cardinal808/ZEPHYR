"""OPDRACHT-plan-wacht-op-verwachte-prijs: a forecast price does not push aside a known gain."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from zephyr_core.planner import Action, Battery, PlannerSettings, Slot, plan
from zephyr_core.price_forecast import DEFAULT_MARGIN, forecast_margin, run_age_now_h

BAT = Battery(capacity_kwh=2.4, charge_kw=2.4, deliver_kw=2.4, eta_in=1.0, eta_out=1.0)


def _day(known: float, forecast: float, margin: float) -> list[Slot]:
    friday = [Slot(0.25, known, 0.05, 0.6, 0.0) for _ in range(4)]
    saturday = [Slot(0.25, forecast, 0.05, 0.6, 0.0, uncertainty=margin) for _ in range(4)]
    return friday + saturday


def _delivers_friday(slots: list[Slot]) -> bool:
    result = plan(slots, BAT, 2.4, PlannerSettings(steps=24))
    return all(a is Action.DELIVER for a in result.actions[:4])


def test_a_known_peak_wins_from_a_forecast_within_its_error() -> None:
    assert _delivers_friday(_day(0.39, 0.44, 0.10))  # 0.44 − 0.10 < 0.39


def test_a_forecast_well_above_still_wins() -> None:
    assert not _delivers_friday(_day(0.39, 0.55, 0.10))  # 0.55 − 0.10 > 0.39


def test_without_a_margin_as_before() -> None:
    assert not _delivers_friday(_day(0.39, 0.44, 0.0))


def test_the_margin_per_day_ahead_and_for_an_old_run() -> None:
    quality = {"1": {"mean_error": 0.086}, "2": {"mean_error": 0.104}}
    assert forecast_margin(quality, 2, 10.0) == pytest.approx(0.104)
    assert forecast_margin(quality, 2, 44.0) == pytest.approx(0.156)  # an old run: more
    assert forecast_margin(quality, 3, None) == pytest.approx(0.104)  # the nearest day measured
    assert forecast_margin({}, 1, None) == DEFAULT_MARGIN


def test_the_run_age_counts_to_now() -> None:
    """OPDRACHT-marge-runleeftijd-tot-nu: a run of 22:47 is 13 minutes old at 23:00, whatever quarter
    its first used price is (the day after tomorrow 00:00); a run of a day and a half ago is old."""
    now = datetime(2027, 1, 1, 22, 0, tzinfo=UTC)  # 23:00 in Amsterdam
    quality = {"2": {"mean_error": 0.037}}
    fresh = run_age_now_h(now - timedelta(minutes=13), now)
    assert fresh == pytest.approx(0.2)
    assert forecast_margin(quality, 2, fresh) == pytest.approx(0.037)  # no × 1.5
    old = run_age_now_h(now - timedelta(hours=30), now)
    assert forecast_margin(quality, 2, old) == pytest.approx(0.0555)
    assert run_age_now_h(None, now) is None
