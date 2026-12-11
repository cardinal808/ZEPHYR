"""VERZOEK-zephyr-kern-0.14-zonnebonus: fixed hours per month, a yearly cap and no bonus on battery export."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from zephyr_core.planner import Action, Battery, Slot, step
from zephyr_core.tariff_table import parse_table
from zephyr_core.vendor.energieprijzen_core.pricing import bonus_count_from, resolve_rates

ROOT = Path(__file__).resolve().parents[2]
TABLE = json.loads((ROOT / "custom_components/zephyr/data/tariffs.json").read_text(encoding="utf-8"))
NL = ZoneInfo("Europe/Amsterdam")
DAY = dt.date(2027, 1, 5)


def test_the_core_resolves_budget_thuis_2027() -> None:
    rates = resolve_rates(TABLE, "budget_thuis", DAY, {"markup_import": 0.02})
    assert rates.bonus_window == "monthly_hours"
    assert rates.bonus_hours is not None and rates.bonus_hours[0] == (540, 1020)
    assert rates.bonus_kwh_year == 5000
    assert rates.bonus_battery is False
    assert bonus_count_from(rates, DAY, dt.date(2026, 3, 15)) == dt.date(2027, 1, 1)
    assert bonus_count_from(rates, dt.date(2027, 3, 15), dt.date(2026, 3, 15)) == dt.date(2027, 3, 15)


def _tariffs() -> object:
    tariffs = parse_table(TABLE).tariffs("budget_thuis", DAY, {"markup_import": 0.02, "markup_export": 0.0})
    assert tariffs is not None
    return tariffs


def test_zephyr_sells_with_the_bonus_in_the_window_only_and_never_from_the_battery() -> None:
    t = _tariffs()
    noon = dt.datetime(2027, 1, 5, 12, 0, tzinfo=NL)
    assert t.sell(0.10, noon)[0] == pytest.approx(0.13)  # type: ignore[attr-defined]
    assert t.sell_battery(0.10, noon) == pytest.approx(0.10)  # type: ignore[attr-defined]
    for hour in (8, 17):
        start = dt.datetime(2027, 1, 5, hour, 0, tzinfo=NL)
        assert t.sell(0.10, start)[0] == pytest.approx(0.10)  # type: ignore[attr-defined]
    # The yearly cap reached: no bonus.
    full = dataclasses.replace(t, bonus_used_kwh=5000.0)  # type: ignore[type-var]
    assert full.sell(0.10, noon)[0] == pytest.approx(0.10)
    assert full.as_dict()["bonus_hours"][0] == [540, 1020]


def test_the_planner_prices_battery_export_without_the_bonus() -> None:
    bat = Battery(capacity_kwh=4.0, charge_kw=2.4, deliver_kw=2.4, eta_in=1.0, eta_out=1.0)
    with_bonus = Slot(0.25, 0.30, 0.13, 0.0, 0.0)
    without = Slot(0.25, 0.30, 0.13, 0.0, 0.0, sell_battery=0.10)
    a = step(with_bonus, bat, 4.0, Action.EXPORT)
    b = step(without, bat, 4.0, Action.EXPORT)
    assert a.grid_export == pytest.approx(0.6) and a.cost == pytest.approx(-0.6 * 0.13)
    assert b.cost == pytest.approx(-0.6 * 0.10)
    # Solar export keeps the bonus.
    sun = step(Slot(0.25, 0.30, 0.13, 0.0, 1.0, sell_battery=0.10), bat, 4.0, Action.HOLD)
    assert sun.cost == pytest.approx(-sun.grid_export * 0.13)


def test_battery_export_shows_the_price_without_the_bonus() -> None:
    """Review 11-12: the plan's export revenue, its X block and the why-note price battery export
    as the planner does (``sell_battery``), not with the solar bonus."""
    from zephyr_core.forecast_plan import BatteryInput, HorizonSlot, make_plan
    from zephyr_core.planner import PlannerSettings

    start = dt.datetime(2027, 1, 4, 18, tzinfo=ZoneInfo("Europe/Amsterdam"))
    slots = [HorizonSlot(start + dt.timedelta(minutes=15 * i), 0.30, 0.40, 0.40, 0.0, 0.0, False, sell_battery=0.35) for i in range(4)] + [
        HorizonSlot(start + dt.timedelta(hours=1, minutes=15 * i), 0.10, 0.10, 0.10, 0.0, 0.0, False) for i in range(8)
    ]
    bat = BatteryInput(capacity_kwh=11.04, soc=90.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    outcome = make_plan(slots, bat, start, PlannerSettings(allow_export=True))
    assert outcome.plan.actions[0] is Action.EXPORT
    assert outcome.planned_export_revenue == pytest.approx(outcome.planned_export_kwh * 0.35)
    assert outcome.blocks[0].price == pytest.approx(0.35)


def test_a_forecast_refill_releases_the_buffer_only_with_its_margin() -> None:
    from zephyr_core.planner import PlannerSettings, release_buffer

    bat = Battery(capacity_kwh=5.0, charge_kw=2.4, deliver_kw=2.4, reserve_kwh=1.0)
    known = [Slot(0.25, 0.45, 0.1, 0.4, 0.0), Slot(0.25, 0.30, 0.1, 0.1, 0.0)]
    cfg = PlannerSettings(buffer_release_hours=8)
    assert release_buffer(known, bat, cfg)[0].reserve_free
    forecast = [known[0], dataclasses.replace(known[1], uncertainty=0.10)]
    assert not release_buffer(forecast, bat, cfg)[0].reserve_free
