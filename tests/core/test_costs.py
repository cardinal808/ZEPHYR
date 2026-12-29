"""Cost log (B38, SPEC-kosten): prices, the three situations, pools, net metering per year."""

from __future__ import annotations

import datetime as dt

import pytest

from zephyr_core.costs import (
    Pools,
    QuarterInput,
    QuarterMeter,
    Tariffs,
    add_to_day,
    counter_delta,
    counter_keeps_basis,
    evaluate,
    summarize,
    to_csv,
)

UTC = dt.UTC
T = Tariffs(energy_tax=0.09161, vat=21.0, markup_import=0.0165, markup_export=0.0)
T2026 = dt.datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
T2027 = dt.datetime(2027, 3, 1, 12, 0, tzinfo=UTC)


def q(start: dt.datetime = T2026, **kw: float | None) -> QuarterInput:
    values: dict[str, float | None] = {
        "import_kwh": 0.0,
        "export_kwh": 0.0,
        "charge_kwh": 0.0,
        "discharge_kwh": 0.0,
        "solar_kwh": 0.0,
        "market": 0.10,
    }
    values.update(kw)
    return QuarterInput(start=start, minutes=15, **values)  # type: ignore[arg-type]


def test_prices_with_and_without_saldering() -> None:
    assert T.buy(0.10) == pytest.approx((0.10 + 0.0165 + 0.09161) * 1.21)
    sell, part = T.sell(0.10, T2026)
    # Within net metering the supplier gives the import margin back (energieprijzen_core, P4).
    assert sell == pytest.approx(T.buy(0.10))
    assert part == pytest.approx(sell - 0.10)
    assert T.sell(0.10, T2027) == (pytest.approx(0.10), 0.0)
    # Negative market price: import still costs the tax, export costs money without saldering.
    assert T.sell(-0.05, T2027)[0] == pytest.approx(-0.05)


def test_no_battery_no_solar_matches_actual() -> None:
    r = evaluate(q(import_kwh=0.3), T, Pools())
    assert r["cost"] == r["cost_no_battery"] == r["cost_no_solar"] == pytest.approx(0.3 * T.buy(0.10), abs=1e-5)
    assert r["house_kwh"] == 0.3


def test_solar_surplus_into_battery_then_evening() -> None:
    pools = Pools()
    # Noon: 1 kWh solar, house 0.2, battery takes 0.8 (no export).
    noon = evaluate(q(solar_kwh=1.0, charge_kwh=0.8), T, pools)
    assert noon["cost"] == 0.0
    assert noon["export_no_battery_kwh"] == pytest.approx(0.8)
    assert noon["cost_no_battery"] == pytest.approx(-0.8 * T.sell(0.10, T2026)[0], abs=1e-5)
    assert pools.solar_kwh == pytest.approx(0.8)
    # Evening, expensive: the battery delivers 0.7 for the house.
    evening = evaluate(q(dt.datetime(2026, 11, 25, 18, tzinfo=UTC), discharge_kwh=0.7, market=0.30, stored_kwh=0.0), T, pools)
    assert evening["cost"] == 0.0
    assert evening["cost_no_battery"] == pytest.approx(0.7 * T.buy(0.30), abs=1e-5)
    # All delivered energy came from solar; the battery is empty after it, so the loss (0.1 kWh)
    # also counts against solar via the battery: value = 0.7 × buy − all given-up export revenue.
    expected = 0.7 * T.buy(0.30) - 0.8 * T.sell(0.10, T2026)[0]
    assert evening["solar_via_battery"] == pytest.approx(expected, abs=1e-5)
    day: dict[str, float] = {}
    add_to_day(day, noon)
    add_to_day(day, evening)
    s = summarize({"2026-11-25": day}, dt.date(2026, 11, 25), dt.date(2026, 11, 25), T).as_dict()
    # Without solar: house 0.2 at noon + 0.7 in the evening from the grid.
    assert s["cost_no_solar"] == pytest.approx(0.2 * T.buy(0.10) + 0.7 * T.buy(0.30), abs=0.01)
    assert s["savings_trade"] == pytest.approx(0.0, abs=0.01)  # the battery only moved solar
    assert s["savings"] == pytest.approx(s["cost_no_solar"] - s["cost"], abs=0.01)


def test_grid_charging_is_trade() -> None:
    pools = Pools()
    night = evaluate(q(dt.datetime(2026, 11, 25, 2, tzinfo=UTC), import_kwh=1.0, charge_kwh=1.0, market=0.05), T, pools)
    evening = evaluate(q(dt.datetime(2026, 11, 25, 18, tzinfo=UTC), discharge_kwh=0.9, market=0.35), T, pools)
    assert pools.solar_kwh == 0.0 and night["solar_via_battery"] == 0.0 and evening["solar_via_battery"] == 0.0
    day: dict[str, float] = {}
    add_to_day(day, night)
    add_to_day(day, evening)
    s = summarize({"2026-11-25": day}, dt.date(2026, 11, 25), dt.date(2026, 11, 25), T).as_dict()
    trade = 0.9 * T.buy(0.35) - 1.0 * T.buy(0.05)
    assert s["savings_battery"] == pytest.approx(trade, abs=0.01)
    assert s["savings_trade"] == pytest.approx(trade, abs=0.01)


def test_pools_capped_by_stored_energy() -> None:
    pools = Pools(solar_kwh=4.0, grid_kwh=4.0, solar_value=0.8)
    evaluate(q(stored_kwh=2.0), T, pools)  # type: ignore[arg-type]
    assert pools.solar_kwh == pytest.approx(1.0) and pools.grid_kwh == pytest.approx(1.0)
    assert pools.solar_value == pytest.approx(0.2)


def test_quarter_without_price_keeps_energy() -> None:
    r = evaluate(q(import_kwh=0.2, market=None), T, Pools())
    assert r["cost"] is None and r["import_kwh"] == 0.2
    day: dict[str, float] = {}
    add_to_day(day, r)
    assert day["no_price"] == 1 and day["import_kwh"] == 0.2
    s = summarize({"2026-11-25": day}, dt.date(2026, 11, 25), dt.date(2026, 11, 25), T)
    assert s.cost is None and s.as_dict()["quarters_without_price"] == 1


def test_without_solar_counter_battery_savings_still_known() -> None:
    r = evaluate(q(import_kwh=0.0, discharge_kwh=0.5, solar_kwh=None, market=0.3), T, Pools())
    day: dict[str, float] = {}
    add_to_day(day, r)
    s = summarize({"2026-11-25": day}, dt.date(2026, 11, 25), dt.date(2026, 11, 25), T)
    assert s.savings_battery == pytest.approx(0.5 * T.buy(0.3), abs=1e-4)
    assert s.savings_solar is None and s.as_dict()["includes_solar"] is False


def test_yearly_saldering_correction_only_for_the_surplus() -> None:
    days = {"2026-06-01": {}, "2026-12-01": {}}
    add_to_day(days["2026-06-01"], evaluate(q(dt.datetime(2026, 6, 1, 12, tzinfo=UTC), export_kwh=3.0), T, Pools()))
    add_to_day(days["2026-12-01"], evaluate(q(dt.datetime(2026, 12, 1, 18, tzinfo=UTC), import_kwh=1.0), T, Pools()))
    year = summarize(days, dt.date(2026, 1, 1), dt.date(2026, 12, 31), T)
    _, part = T.sell(0.10, T2026)
    assert year.saldering_correction == pytest.approx(2.0 / 3.0 * 3.0 * part, abs=1e-4)
    month = summarize(days, dt.date(2026, 6, 1), dt.date(2026, 6, 30), T)
    assert month.saldering_correction == 0.0
    # From 2027 no netting part at all.
    assert summarize(days, dt.date(2027, 1, 1), dt.date(2027, 12, 31), T).saldering_correction == 0.0


def test_meter_integrates_and_skips_gaps() -> None:
    m = QuarterMeter()
    m.sample(0.0, 1000.0, 0.0, 500.0)
    m.sample(1.0, -2000.0, 600.0, 0.0, 100.0)
    m.sample(2.0, None, 600.0, 0.0, 100.0)  # P1 stale from here
    m.sample(40.0, 1000.0, 0.0)  # 38 s gap: not integrated
    done = m.take(41.0)
    assert done.import_kwh == pytest.approx(1000 / 3600 / 1000 + 1 / 3600)
    assert done.export_kwh == pytest.approx(2000 / 3600 / 1000)
    assert done.discharge_kwh == pytest.approx(0.5 / 3600)
    assert done.charge_kwh == pytest.approx(0.6 / 3600)
    assert done.grid_seconds == 3.0 and done.battery_seconds == 3.0
    assert m.import_kwh == 0.0
    m.sample(42.0, 1000.0, 0.0)
    assert m.take(42.0).import_kwh == pytest.approx(1 / 3600)  # the held 1000 W from 41 s


def test_meter_battery_coverage_only_with_all_sets() -> None:
    m = QuarterMeter()
    m.sample(0.0, 0.0, 1000.0, 0.0, 0.0, battery_complete=False)  # one set beyond the hold
    m.sample(2.0, 0.0, 1000.0)
    done = m.take(3.0)
    assert done.charge_kwh == pytest.approx(3 / 3600)
    assert done.battery_seconds == 1.0  # only the last second had every set
    m.sample(4.0, 0.0, None)  # no set at all
    assert m.take(5.0).charge_kwh == pytest.approx(1 / 3600)  # 3→4 s still held, 4→5 s nothing


def test_counter_delta() -> None:
    assert counter_delta(10.0, 10.5) == 0.5
    assert counter_delta(4000.0, 0.3) == 0.3  # new meter
    assert counter_delta(None, 1.0) is None


def test_counter_glitches_count_nothing() -> None:
    # OPDRACHT-teller-sprong: 5 559 kWh → 0 → 5 559 kWh became 5 559 kWh in one quarter.
    assert counter_delta(5559.0, 0.0) is None and counter_keeps_basis(5559.0, 0.0)
    assert counter_delta(5559.0, 5558.9) is None and counter_keeps_basis(5559.0, 5558.9)
    assert counter_keeps_basis(5559.0, None)
    assert counter_delta(5559.0, 5559.4) == pytest.approx(0.4)  # the basis kept: back on track
    assert counter_delta(5559.0, 0.2) == 0.2 and not counter_keeps_basis(5559.0, 0.2)  # a real reset
    assert counter_delta(0.0, 5559.0) is None  # impossible in one quarter
    assert counter_delta(0.0, 40.0, quarters=4) == 40.0  # over an hour it fits


@pytest.mark.parametrize(("day", "quarters"), [("2026-03-29", 92), ("2026-10-25", 100)])
def test_dst_days_count_all_quarters(day: str, quarters: int) -> None:
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Amsterdam")
    start = dt.datetime.fromisoformat(day).replace(tzinfo=tz).astimezone(UTC)
    end = (dt.datetime.fromisoformat(day) + dt.timedelta(days=1)).replace(tzinfo=tz).astimezone(UTC)
    days: dict[str, dict[str, float]] = {}
    t = start
    while t < end:
        key = t.astimezone(tz).date().isoformat()
        add_to_day(days.setdefault(key, {}), evaluate(q(t, import_kwh=0.1), T, Pools()))
        t += dt.timedelta(minutes=15)
    assert days[day]["quarters"] == quarters
    assert days[day]["import_kwh"] == pytest.approx(quarters * 0.1)


def test_csv_has_header_and_rows() -> None:
    text = to_csv([evaluate(q(import_kwh=0.1), T, Pools())])
    lines = text.strip().split("\n")
    assert lines[0].startswith("start,minutes,import_kwh")
    assert len(lines) == 2


def test_solar_bonus_only_in_daylight_and_when_positive() -> None:
    zp = Tariffs(markup_import=0.0165, markup_export=0.0165, solar_bonus=10.0, bonus_base="market_plus_markup")
    # Net metering 2026: export at the import price (1-to-1), plus 10 % over (market + margin) by day.
    night, _ = zp.sell(0.10, T2026)
    day, part = zp.sell(0.10, T2026, daylight=True)
    assert night == pytest.approx(zp.buy(0.10))
    assert day == pytest.approx(night + 0.1 * (0.10 + 0.0165))
    assert part == pytest.approx(night - (0.10 + 0.0165))  # the bonus is not part of net metering
    assert zp.sell(-0.05, T2026, daylight=True)[0] == pytest.approx(zp.sell(-0.05, T2026)[0])
    # 2027: market + margin, VAT only when the supplier pays it, plus the bonus.
    assert zp.sell(0.10, T2027, daylight=True)[0] == pytest.approx(0.1165 * 1.1)
    with_vat = Tariffs(markup_export=0.02, solar_bonus=10.0, export_vat=True)
    assert with_vat.sell(0.10, T2027)[0] == pytest.approx(0.12 * 1.21)


def test_a_counter_of_today_starting_at_0_is_a_reset() -> None:
    """OPDRACHT-zonteller-dagreset: 0.721 → 0.0 at night, then 0.0, 0.05, 0.12: a reset after one
    held quarter, the energy from the low value on. A single 0 and back at 0.721: a glitch."""
    from zephyr_core.costs import counter_step

    basis, dropped = 0.721, None
    steps = []
    for reading in (0.0, 0.0, 0.0, 0.05, 0.12):
        step = counter_step(basis, dropped, reading)
        steps.append((step.kind, step.delta))
        basis, dropped = step.basis, step.dropped
    assert steps == [("pending", None), ("reset", 0.0), ("ok", 0.0), ("ok", pytest.approx(0.05)), ("ok", pytest.approx(0.07))]

    first = counter_step(0.721, None, 0.0)
    back = counter_step(first.basis, first.dropped, 0.73)
    assert (first.kind, back.kind, back.basis) == ("pending", "glitch", 0.73) and back.delta == pytest.approx(0.009)
    assert counter_step(5559.0, None, 0.2).kind == "reset"  # a small value above 0 at once, as before
    assert counter_step(5559.0, None, 5558.9).kind == "pending"
    assert counter_step(1.0, None, None).kind == "unknown" and counter_step(None, None, 3.0).kind == "start"
    assert counter_step(1.0, None, 50.0).kind == "jump"


def test_counter_caps_per_quarter() -> None:
    """OPDRACHT-teller-dag-corrigeren §1: a tighter limit than 25 kWh per quarter."""
    from zephyr_core.costs import MAX_COUNTER_QUARTER_KWH, counter_delta, counter_step, grid_quarter_cap, solar_quarter_cap

    assert solar_quarter_cap({"2026-12-07": 1.2}) == MAX_COUNTER_QUARTER_KWH  # too few days yet
    cap = solar_quarter_cap({"2026-12-05": 0.8, "2026-12-06": 1.2, "2026-12-07": 0.4})
    assert cap == pytest.approx(1.8)
    assert solar_quarter_cap({"a": 0.1, "b": 0.1, "c": 0.1}) == 0.5  # at least 0.5 kWh
    assert counter_delta(100.0, 103.0, 1, cap) is None  # 3 kWh after a highest of 1.2: a jump
    assert counter_delta(100.0, 101.5, 1, cap) == pytest.approx(1.5)
    assert counter_step(100.0, None, 103.0, max_kwh=cap).kind == "jump"
    assert grid_quarter_cap(25, 3) == pytest.approx(25 * 3 * 230 * 0.25 / 1000)


def test_a_fixed_contract_has_costs_without_a_market_price() -> None:
    """OPDRACHT-vast-contract-zonder-prijssensor F1: the contract's rules, the market at 0; off-peak at night."""
    import dataclasses

    from zephyr_core.costs import FixedAmounts

    fixed = dataclasses.replace(T, fixed=FixedAmounts(supply=0.1271, supply_offpeak=0.1371, feed_in=0.15, feed_in_cost=0.1125))
    day = evaluate(q(import_kwh=0.25, market=None), fixed, Pools())
    assert day["market"] is None and day["cost"] is not None
    assert day["buy"] == pytest.approx(fixed.buy(0.0, T2026), abs=1e-4)
    night_start = dt.datetime(2026, 11, 25, 23, 0, tzinfo=UTC)  # 00:00 local, a weekday: off-peak
    night = evaluate(q(night_start, import_kwh=0.25, market=None), fixed, Pools())
    assert night["buy"] == pytest.approx(fixed.buy(0.0, night_start), abs=1e-4) and night["buy"] > day["buy"]
    with_market = evaluate(q(import_kwh=0.25, market=0.30), fixed, Pools())
    assert with_market["market"] == 0.30 and with_market["buy"] == day["buy"]  # the contract, not the market
    assert evaluate(q(import_kwh=0.25, market=None), T, Pools())["cost"] is None  # dynamic without a price: none


# --- #886: a fixed contract to compare with --------------------------------------------------------

from zephyr_core.costs import FixedAmounts, compare_quarter  # noqa: E402

FIXED = FixedAmounts(supply=0.20, supply_offpeak=0.15, feed_in=0.05, feed_in_cost=0.01)
TC = Tariffs(
    energy_tax=0.09161, vat=21.0, markup_import=0.0165, markup_export=0.0, fixed_month=30.0, compare=FIXED, compare_fixed_month=40.0
)


def test_the_comparison_prices_the_flows_without_the_battery_at_the_fixed_rates() -> None:
    """Charging from the grid at night is left out (with a fixed price trading earns nothing):
    the quarter imports only what the house used; a weekday noon is the normal rate."""
    start = dt.datetime(2027, 3, 3, 11, 0, tzinfo=UTC)  # Wednesday 12:00 local
    record = evaluate(q(start, import_kwh=1.5, charge_kwh=1.0), TC, Pools(), 31)
    buy = (0.20 + 0.09161) * 1.21
    assert record["import_no_battery_kwh"] == pytest.approx(0.5)
    assert record["cost_compare"] == pytest.approx(0.5 * buy, abs=1e-4)
    assert record["saldering_compare"] == 0.0  # no net metering in 2027
    assert record["fixed_compare"] == pytest.approx(40.0 / 31 / 96, abs=1e-5)
    # Off-peak (the weekend) and export: feed-in minus the export costs incl. VAT.
    sat = dt.datetime(2027, 3, 6, 11, 0, tzinfo=UTC)
    out = compare_quarter(sat, 15, 0.2, 1.0, TC, 31)
    assert out is not None
    assert out["cost_compare"] == pytest.approx(0.2 * (0.15 + 0.09161) * 1.21 - 1.0 * (0.05 - 0.01 * 1.21), abs=1e-4)
    # Without a comparison: no fields at all.
    assert "cost_compare" not in evaluate(q(start, import_kwh=1.0), T, Pools(), 31)
    assert compare_quarter(sat, 15, 0.2, 1.0, T, 31) is None


def test_the_comparison_adds_up_with_net_metering_and_the_difference_includes_fixed_costs() -> None:
    """2026 with net metering: export is netted against use for the fixed contract too; the yearly
    correction applies to its part when export exceeds use. The difference is incl. fixed costs,
    positive = the real contract was cheaper."""
    day: dict[str, float] = {}
    start = dt.datetime(2026, 1, 1, 11, 0, tzinfo=UTC)
    pools = Pools()
    for i, kw in enumerate(({"import_kwh": 2.0}, {"export_kwh": 3.0})):
        add_to_day(day, evaluate(q(start + dt.timedelta(minutes=15 * i), **kw), TC, pools, 31))
    assert day["compare_priced"] == 2 and day["priced"] == 2
    s = summarize({"2026-01-01": day}, dt.date(2026, 1, 1), dt.date(2026, 12, 31), TC)
    assert s.compare_complete and s.compare_quarters_missing == 0
    # 1 kWh more exported than used: that part of the netting is taken back.
    assert s.saldering_correction_compare == pytest.approx(day["saldering_compare"] / 3, abs=1e-6)
    assert s.cost_compare == pytest.approx(day["cost_compare"] + day["saldering_compare"] / 3, abs=1e-6)
    real = s.cost + day["fixed"]  # no battery: no content change
    assert s.compare_difference == pytest.approx(s.cost_compare + day["fixed_compare"] - real, abs=1e-6)
    d = s.as_dict()
    assert d["cost_compare_incl_fixed"] == pytest.approx(round(s.cost_compare + day["fixed_compare"], 2))
    assert d["compare_quarters_missing"] == 0


def test_quarters_without_the_comparison_are_counted_and_left_out_of_the_difference() -> None:
    day: dict[str, float] = {}
    pools = Pools()
    add_to_day(day, evaluate(q(T2027, import_kwh=1.0), T, pools, 31))  # before the comparison was set
    add_to_day(day, evaluate(q(T2027 + dt.timedelta(minutes=15), import_kwh=1.0), TC, pools, 31))
    s = summarize({"2027-03-01": day}, dt.date(2027, 3, 1), dt.date(2027, 3, 1), TC)
    assert not s.compare_complete and s.compare_quarters_missing == 1
    second = day["cost_with_compare"]
    assert s.compare_difference == pytest.approx(day["cost_compare"] + day["fixed_compare"] - second - day["fixed_with_compare"], abs=1e-6)
    empty = summarize({"2027-03-01": {"priced": 1, "cost": 1.0}}, dt.date(2027, 3, 1), dt.date(2027, 3, 1), T)
    assert empty.cost_compare is None and empty.compare_difference is None and empty.as_dict()["compare_quarters_missing"] == 0


def test_the_double_energy_tax_correction_is_counted_apart() -> None:
    """Core 0.22: grid power that the battery stored and exports again gets the energy tax incl.
    VAT back when the supplier corrects it; solar through the battery and home use do not. It is
    an expected refund, not part of the cost."""
    import dataclasses

    relief = dataclasses.replace(T, battery_tax_relief=True, battery_tax_relief_settlement="monthly")
    pools = Pools()
    night = dt.datetime(2027, 3, 3, 1, 0, tzinfo=UTC)
    day: dict[str, float] = {}
    add_to_day(day, evaluate(q(night, import_kwh=2.0, charge_kwh=2.0), relief, pools, 31))  # 2 kWh from the grid
    evening = night + dt.timedelta(hours=17)
    record = evaluate(q(evening, export_kwh=1.5, discharge_kwh=1.5), relief, pools, 31)
    rate = relief.energy_tax * relief.vat_factor
    assert record["tax_relief_kwh"] == pytest.approx(1.5) and record["tax_relief"] == pytest.approx(1.5 * rate, abs=1e-4)
    add_to_day(day, record)
    s = summarize({"2027-03-03": day}, dt.date(2027, 3, 3), dt.date(2027, 3, 3), relief)
    assert s.as_dict()["tax_relief_expected"] == pytest.approx(round(1.5 * rate, 2))
    assert s.cost == pytest.approx(day["cost"])  # not in the cost
    # Without the correction nothing; discharged at home (no export) nothing either.
    assert "tax_relief" not in evaluate(q(evening, export_kwh=1.5, discharge_kwh=1.5), T, Pools(), 31)
    pools = Pools()
    evaluate(q(night, import_kwh=2.0, charge_kwh=2.0), relief, pools, 31)
    assert evaluate(q(evening, import_kwh=0.0, discharge_kwh=1.0), relief, pools, 31)["tax_relief"] == 0.0
