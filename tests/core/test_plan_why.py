"""Why this plan: reasons per block and notes (OPDRACHT-waarom-dit-plan)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from test_forecast_plan import TZ, _horizon, _midnight, _raw

from zephyr_core.forecast_plan import BatteryInput, horizon_markets, make_plan, market_slots
from zephyr_core.plan_why import explain, room_days
from zephyr_core.planner import Action, PlannerSettings

SETTINGS = PlannerSettings(wear_cost=0.03)


def _plan(day: list[float], bat: BatteryInput, load: float = 0.2, solar: float = 0.0, settings: PlannerSettings = SETTINGS):  # type: ignore[no-untyped-def]
    today, tomorrow = _midnight(2026, 11, 26), _midnight(2026, 11, 27)
    slots = market_slots({"raw_today": _raw(today, day), "raw_tomorrow": _raw(tomorrow, day)})
    now = today + timedelta(hours=1)
    outcome = make_plan(_horizon(horizon_markets(slots, now, TZ), now, load=load, solar=solar), bat, now, settings)
    explain(outcome, settings, TZ)
    return outcome


EMPTY = BatteryInput(capacity_kwh=11.04, soc=10.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
NIGHT_EVENING = [0.05] * 6 + [0.15] * 11 + [0.40] * 4 + [0.15] * 3


def test_cheap_night_dear_evening_charge_grid_pays() -> None:
    outcome = _plan(NIGHT_EVENING, EMPTY)
    charge = next(b for b in outcome.blocks if b.action is Action.CHARGE)
    why = charge.why
    assert why is not None and why["code"] == "charge_grid"
    assert why["value_later"] - why["cost_in_battery"] >= SETTINGS.grid_charge_cost  # invariant
    assert why["gain"] > 0
    assert why["peak"]["price"] >= why["value_later"]
    assert why["later_from"] < why["later_to"]
    assert why["limit"] in ("full", "enough") and why["soc_end"] > EMPTY.soc
    deliver = next(b for b in outcome.blocks if b.action is Action.DELIVER and b.why)
    assert deliver.why is not None and deliver.why["code"] == "deliver"
    assert deliver.why["value_later"] > deliver.why["cost_in_battery"]
    # The old fields stay; why is an extra field.
    d = charge.as_dict()
    assert {"action", "start", "end", "kwh", "price", "indicative", "solar_kwh", "why"} <= set(d)
    codes = [n["code"] for n in outcome.why_notes]
    assert "day_saving" in codes and "no_grid_charge" not in codes
    saving = next(n for n in outcome.why_notes if n["code"] == "day_saving" and n["day"] == "2026-11-27")
    assert saving["cost"] < saving["cost_no_battery"]


def test_flat_day_no_grid_charge() -> None:
    outcome = _plan([0.20] * 24, EMPTY)
    assert not [b for b in outcome.blocks if b.action is Action.CHARGE]
    note = next(n for n in outcome.why_notes if n["code"] == "no_grid_charge")
    assert note["best_gain"] < 0


def test_solar_into_the_battery() -> None:
    from zephyr_core.forecast_plan import build_horizon

    today = _midnight(2026, 11, 26)
    day = [0.20] * 17 + [0.60] * 4 + [0.20] * 3
    slots = market_slots({"raw_today": _raw(today, day), "raw_tomorrow": _raw(_midnight(2026, 11, 27), day)})
    now = today + timedelta(hours=1)
    horizon = build_horizon(
        horizon_markets(slots, now, TZ),
        now,
        buy=lambda t, m: m + 0.12,
        sell=lambda t, m, d: m,
        load=lambda t, ahead: 0.15,
        solar=lambda t: 0.4 if 9 <= t.astimezone(TZ).hour < 14 else 0.0,
        daylight=lambda t: 9 <= t.astimezone(TZ).hour < 14,
    )
    half = BatteryInput(capacity_kwh=11.04, soc=40.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    outcome = make_plan(horizon, half, now, SETTINGS)
    explain(outcome, SETTINGS, TZ)
    solar = next(b for b in outcome.blocks if b.why and b.why["code"] == "charge_solar")
    assert solar.why is not None and solar.why["soc_end"] > half.soc


def test_hold_before_the_peak() -> None:
    full = BatteryInput(capacity_kwh=11.04, soc=90.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    outcome = _plan([0.20] * 17 + [0.60] * 4 + [0.20] * 3, full)
    hold = next(b for b in outcome.blocks if b.action is Action.HOLD and b.why and b.why["code"] == "hold_for_later")
    assert hold.why is not None and hold.why["value_later"] > 0.5 and hold.why["peak"]["price"] >= 0.6


def test_empty_with_buffer_note() -> None:
    bat = BatteryInput(capacity_kwh=10.0, soc=60.0, min_soc=10.0, max_soc=90.0, charge_kw=2.4, deliver_kw=2.4, buffer=10.0)
    outcome = _plan([0.40] * 20 + [0.10] * 4, bat, load=0.3)
    note = next(n for n in outcome.why_notes if n["code"] == "buffer")
    assert note["buffer_pct"] == 10.0 and note["min_soc"] == 10.0 and note["from"]


def test_buffer_used_note() -> None:
    bat = BatteryInput(capacity_kwh=10.0, soc=40.0, min_soc=10.0, max_soc=90.0, charge_kw=2.4, deliver_kw=2.4, buffer=10.0)
    settings = PlannerSettings(wear_cost=0.03, buffer_release_hours=8)
    outcome = _plan([0.30] * 3 + [0.90] * 3 + [0.20] * 18, bat, load=0.4, settings=settings)
    note = next(n for n in outcome.why_notes if n["code"] == "buffer_used")
    assert note["kwh"] > 0 and note["refill_at"] is not None and note["refill_at"] > note["from"]
    assert not [n for n in outcome.why_notes if n["code"] == "buffer"]


def _sunny(sun_kwh: float):  # type: ignore[no-untyped-def]
    from zephyr_core.forecast_plan import build_horizon

    today = _midnight(2026, 11, 26)
    day = [0.05] * 6 + [0.35] * 3 + [0.10] * 8 + [0.60] * 4 + [0.25] * 3
    slots = market_slots({"raw_today": _raw(today, day), "raw_tomorrow": _raw(_midnight(2026, 11, 27), day)})
    now = today + timedelta(hours=1)
    horizon = build_horizon(
        horizon_markets(slots, now, TZ),
        now,
        buy=lambda t, m: m + 0.12,
        sell=lambda t, m, d: m,
        load=lambda t, ahead: 0.15,
        solar=lambda t: sun_kwh if 9 <= t.astimezone(TZ).hour < 15 else 0.0,
        daylight=lambda t: 9 <= t.astimezone(TZ).hour < 15,
    )
    empty = BatteryInput(capacity_kwh=11.04, soc=10.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    outcome = make_plan(horizon, empty, now, SETTINGS)
    explain(outcome, SETTINGS, TZ)
    return outcome


def test_grid_charging_stops_early_for_the_sun() -> None:
    outcome = _sunny(0.5)  # 2 kW of sun over 6 h: the battery fills from the sun
    charge = next(b for b in outcome.blocks if b.action is Action.CHARGE)
    assert charge.why is not None and charge.why["limit"] == "solar"
    assert charge.why["solar_kwh_later"] > 1.0
    day = next(n for n in outcome.why_notes if n["code"] == "solar_day")
    assert day["to_battery_kwh"] > 1.0


def test_little_sun_goes_to_the_house() -> None:
    outcome = _sunny(0.03)  # 120 W: less than the house uses
    day = next(n for n in outcome.why_notes if n["code"] == "solar_day")
    assert day["kwh"] > 0 and day["to_battery_kwh"] == 0 and day["to_house_kwh"] == day["kwh"]


# --- OPDRACHT-waarom-ruimte-maken: tariffs of 2027 (no netting): buy = market + 0.15, sell = market ---

SPRING = [0.10] * 6 + [0.22] * 3 + [0.12] * 2 + [0.01] * 4 + [0.10] * 2 + [0.30] * 4 + [0.15] * 3
NEGATIVE = [0.10] * 6 + [0.22] * 3 + [0.12] * 4 + [-0.25] * 2 + [0.10] * 2 + [0.30] * 4 + [0.15] * 3


def _spring(day: list[float], solar_kw: float, allow_export: bool = False, soc: float = 90.0):  # type: ignore[no-untyped-def]
    from zephyr_core.forecast_plan import build_horizon

    today = _midnight(2027, 4, 15)
    slots = market_slots({"raw_today": _raw(today, day), "raw_tomorrow": _raw(_midnight(2027, 4, 16), day)})
    now = today + timedelta(hours=6)
    horizon = build_horizon(
        horizon_markets(slots, now, TZ),
        now,
        buy=lambda t, m: m + 0.15,
        sell=lambda t, m, d: m,
        load=lambda t, ahead: 0.12,
        solar=lambda t: solar_kw / 4 if 11 <= t.astimezone(TZ).hour < 15 else 0.0,
        daylight=lambda t: 7 <= t.astimezone(TZ).hour < 19,
    )
    bat = BatteryInput(capacity_kwh=11.0, soc=soc, min_soc=10.0, max_soc=100.0, charge_kw=2.4, deliver_kw=2.4)
    settings = PlannerSettings(wear_cost=0.02, allow_export=allow_export)
    outcome = make_plan(horizon, bat, now, settings)
    explain(outcome, settings, TZ)
    return outcome


def _codes(outcome) -> list[str]:  # type: ignore[no-untyped-def]
    return [(b.why or {}).get("code", "") for b in outcome.blocks]


def test_deliver_to_make_room_for_the_sun() -> None:
    """April, 90 % at 06:00, 2 kW of sun 11–15 h (±6 kWh surplus): the morning delivery makes room."""
    outcome = _spring(SPRING, 2.0)
    first = outcome.blocks[0]
    assert first.action is Action.DELIVER and first.why is not None
    why = first.why
    assert why["code"] == "deliver_room_solar"
    assert why["surplus_kwh"] > 0 and 0.1 <= why["room_kwh"] <= first.kwh
    full = datetime.fromisoformat(why["full_at"]).astimezone(TZ)
    assert 11 <= full.hour < 15 and full.date().isoformat() == "2027-04-15"
    assert why["sell_then"] < 0.05 and "cost_in_battery" in why  # the deliver fields stay
    note = next(n for n in outcome.why_notes if n["code"] == "make_room")
    assert note["reason"] == "solar" and note["by"] == why["full_at"] and note["kwh"] == why["room_kwh"]
    assert room_days(outcome, TZ)["2027-04-15"]["blocks"] >= 1


def test_export_to_make_room_for_the_sun() -> None:
    """With export on and a morning price above the midday price ÷ η: export_room_solar with a gain."""
    outcome = _spring(SPRING, 2.0, allow_export=True)
    export = next(b for b in outcome.blocks if b.action is Action.EXPORT)
    assert export.why is not None and export.why["code"] == "export_room_solar"
    assert export.why["gain"] > 0 and export.why["sell_now"] > export.why["sell_then"]


def test_deliver_to_make_room_for_negative_prices() -> None:
    """Negative buy price 13–15 h, battery full in the morning: deliver_room_negative."""
    outcome = _spring(NEGATIVE, 0.0, soc=95.0)
    first = outcome.blocks[0]
    assert first.why is not None and first.why["code"] == "deliver_room_negative"
    start = datetime.fromisoformat(first.why["neg_from"]).astimezone(TZ)
    end = datetime.fromisoformat(first.why["neg_to"]).astimezone(TZ)
    assert (start.hour, end.hour) == (13, 15) and first.why["buy_min"] < 0
    note = next(n for n in outcome.why_notes if n["code"] == "make_room")
    assert note["reason"] == "negative" and note["at"] == first.why["neg_from"]


def test_no_room_code_on_a_winter_day_or_a_tiny_surplus() -> None:
    outcome = _plan(NIGHT_EVENING, EMPTY)
    assert not [c for c in _codes(outcome) if "_room_" in c]
    assert not [n for n in outcome.why_notes if n["code"] == "make_room"]
    # Sun just above the house (0.12 kWh per quarter): 16 quarters × 0.003 = ±0.05 kWh surplus a day,
    # from a battery at 99 %: under 0.1 kWh that does not fit, so no room code.
    small = _spring(SPRING, (0.12 + 0.05 / 16) * 4, soc=99.0)
    assert not [c for c in _codes(small) if "_room_" in c]


def _slot(hour: int, buy: float, load: float = 0.25, indicative: bool = False):  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    start = datetime(2026, 11, 26, hour, tzinfo=TZ)
    return SimpleNamespace(start=start, buy=buy, load_kwh=load, indicative=indicative)


def test_flat_day_note_has_a_negative_amount_and_the_pair() -> None:
    outcome = _plan([0.20] * 24, EMPTY)
    note = next(n for n in outcome.why_notes if n["code"] == "no_grid_charge")
    assert note["best_gain_eur"] < 0
    assert note["charge_at"] < note["use_at"]
    assert note["charge_price"] == note["use_price"]


def test_best_gain_eur_small_gain_capped_by_the_house() -> None:
    from zephyr_core.plan_why import _best_gain_eur

    settings = PlannerSettings(wear_cost=0.03, grid_charge_cost=0.0, charge_start_cost=0.02)
    slots = [_slot(1, 0.10), _slot(2, 0.20), _slot(3, 0.30, load=0.5), _slot(4, 0.90, indicative=True)]
    eur, pair, cause = _best_gain_eur(slots, settings, 1.0, 1.0, EMPTY)
    assert cause == "small"
    # 0.20: 0.07/kWh × 0.25; 0.30: 0.17/kWh × 0.5; minus one start. The indicative quarter does not count.
    assert abs(eur - (0.07 * 0.25 + 0.17 * 0.5 - 0.02)) < 1e-9
    assert pair is not None and pair["charge_at"].startswith("2026-11-26T01")
    assert pair is not None and pair["use_at"].startswith("2026-11-26T03")


def test_best_gain_eur_capped_by_the_room() -> None:
    from zephyr_core.plan_why import _best_gain_eur

    settings = PlannerSettings(wear_cost=0.0, grid_charge_cost=0.0, charge_start_cost=0.0)
    small = BatteryInput(capacity_kwh=1.0, soc=10.0, min_soc=10.0, max_soc=60.0, charge_kw=2.4, deliver_kw=2.4)
    slots = [_slot(1, 0.10), _slot(2, 0.50, load=2.0)]
    eur, _, _ = _best_gain_eur(slots, settings, 1.0, 1.0, small)
    assert abs(eur - 0.40 * 0.5) < 1e-9


def test_best_gain_eur_no_later_quarter_pays() -> None:
    from zephyr_core.plan_why import _best_gain_eur

    eur, pair, cause = _best_gain_eur([_slot(1, 0.30), _slot(2, 0.10)], SETTINGS, 0.9, 0.9, EMPTY)
    assert eur < 0 and pair is not None and cause == "spread"


def test_full_battery_is_not_explained_as_a_small_spread() -> None:
    """Audit #5: a full battery and a big spread: the reason is the full battery, not the spread."""
    from zephyr_core.plan_why import _best_gain_eur

    full = BatteryInput(capacity_kwh=11.04, soc=95.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    slots = [_slot(1, 0.20), _slot(2, 0.40, load=0.5)]
    eur, _, cause = _best_gain_eur(slots, SETTINGS, 0.93, 0.93, full)
    assert eur < 0 and cause == "full"


def test_energy_in_the_battery_covers_the_dear_quarters() -> None:
    from zephyr_core.plan_why import _best_gain_eur

    half = BatteryInput(capacity_kwh=10.0, soc=50.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    slots = [_slot(1, 0.20), _slot(2, 0.40, load=0.5), _slot(3, 0.45, load=0.5)]
    eur, _, cause = _best_gain_eur(slots, SETTINGS, 0.93, 0.93, half)
    assert eur < 0 and cause == "covered"
    plan = _plan(
        [0.20] * 6 + [0.40] * 18,
        BatteryInput(capacity_kwh=11.04, soc=95.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4),
        load=0.05,
    )
    note = next((n for n in plan.why_notes if n["code"] == "no_grid_charge"), None)
    assert note is None or note["cause"] in ("full", "covered")


def test_deliver_block_compares_the_price_where_the_battery_delivers() -> None:
    """OPDRACHT-waarom-leveren-prijs-blok: an N block runs on after the battery is empty; its why gives
    the price of the delivered quarters (not the block average) and when it runs empty."""
    day = [0.20] * 6 + [0.30] * 11 + [0.45] * 2 + [0.31] * 5
    small = BatteryInput(capacity_kwh=2.0, soc=10.0, min_soc=10.0, max_soc=100.0, charge_kw=2.4, deliver_kw=2.4)
    outcome = _plan(day, small, load=0.6)
    evening = next(b for b in outcome.blocks if b.action is Action.DELIVER and b.why and b.why.get("empty_from") and b.start.hour >= 16)
    assert evening.why is not None
    # #793: the block's price is where it delivers too (the empty quarters after the peak do not count).
    assert evening.why["value_later"] == pytest.approx(evening.price, abs=0.005)
    assert evening.why["empty_from"] > evening.start.isoformat()


def _friday_saturday(forecast: float):  # type: ignore[no-untyped-def]
    from zephyr_core.forecast_plan import QUARTER, HorizonSlot

    now = datetime(2026, 11, 27, 17, 0, tzinfo=TZ)
    known = [HorizonSlot(now + i * QUARTER, 0.2, 0.39, 0.05, 0.6, 0.0, False) for i in range(4)]
    later = now + timedelta(hours=16)
    ahead = [HorizonSlot(later + i * QUARTER, 0.25, forecast, 0.05, 0.6, 0.0, True, uncertainty=0.10) for i in range(4)]
    bat = BatteryInput(capacity_kwh=2.5, soc=100.0, min_soc=4.0, max_soc=100.0, charge_kw=2.4, deliver_kw=2.4)
    settings = PlannerSettings(wear_cost=0.0, grid_charge_cost=0.0, steps=24)
    outcome = make_plan(known + ahead, bat, now, settings)
    explain(outcome, settings, TZ, indicative=True)
    return outcome


def test_holding_for_a_forecast_is_explained() -> None:
    """OPDRACHT-plan-wacht-op-verwachte-prijs §3."""
    held = _friday_saturday(0.55)
    note = next(n for n in held.why_notes if n["code"] == "hold_for_forecast")
    assert note["forecast_price"] == 0.55 and note["margin"] == 0.10 and note["known_price"] == 0.39
    assert note["day"] == "2026-11-28"
    # Within the forecast's error the known peak is used, and there is no such note.
    used = _friday_saturday(0.44)
    assert not [n for n in used.why_notes if n["code"] == "hold_for_forecast"]
    assert all(a is Action.DELIVER for a in used.plan.actions[:4])


def test_a_pause_for_the_excluded_load_is_explained() -> None:
    """OPDRACHT-onregelmatige-verbruiker-niet-voorspellen §3."""
    from types import SimpleNamespace

    from zephyr_core.plan_why import _paused_for_excluded

    start = datetime(2026, 12, 11, 3, 0, tzinfo=TZ)
    slots = [
        SimpleNamespace(start=start + timedelta(minutes=15 * i), excluded_kwh=0.6 if 2 <= i < 6 else 0.0, indicative=False)
        for i in range(10)
    ]
    actions = [Action.CHARGE] * 2 + [Action.HOLD] * 4 + [Action.CHARGE] * 4
    outcome = SimpleNamespace(slots=slots, plan=SimpleNamespace(actions=actions))
    note = _paused_for_excluded(outcome)  # type: ignore[arg-type]
    assert (
        note is not None and note["kwh"] == 2.4 and note["from"] == slots[2].start.isoformat() and note["to"] == slots[6].start.isoformat()
    )
    actions = [Action.CHARGE] * 10
    assert _paused_for_excluded(SimpleNamespace(slots=slots, plan=SimpleNamespace(actions=actions))) is None  # type: ignore[arg-type]


SKIP_DAY = [0.30, 0.26, 0.26, 0.26, 0.29, 0.29] + [0.45] * 15 + [0.30, 0.288, 0.30]


def test_a_cheaper_stretch_skipped_for_the_start_cost_is_explained() -> None:
    # IDEE-laadstartkosten: one evening hour just cheaper than the dearest night quarter is not
    # charged on its own: a new start costs more than it saves.
    outcome = _plan(SKIP_DAY, EMPTY, settings=PlannerSettings(wear_cost=0.03, charge_start_cost=0.01))
    note = next(n for n in outcome.why_notes if n["code"] == "skip_start_cost")
    assert 0 < note["gain"] < note["cost"] == 0.015
    assert note["from"] < note["to"] <= note["block_from"] < note["block_to"]
    assert not any(b.action is Action.CHARGE and b.start.isoformat() <= note["from"] < b.end.isoformat() for b in outcome.blocks)


def test_no_start_cost_note_when_the_stretch_is_charged_or_there_is_no_start_cost() -> None:
    free = PlannerSettings(wear_cost=0.03, charge_start_cost=0.0, hold_start_cost=0.0)
    assert not any(n["code"] == "skip_start_cost" for n in _plan(SKIP_DAY, EMPTY, settings=free).why_notes)
    assert not any(n["code"] == "skip_start_cost" for n in _plan(NIGHT_EVENING, EMPTY).why_notes)
