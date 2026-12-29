"""B41 (SPEC-airco): a load the battery may not feed, estimated from a coarse energy counter."""

from __future__ import annotations

import dataclasses

import pytest

from zephyr_core.excluded_load import ExcludedLoad, exclusion_for_controller


def _counter_run(load: ExcludedLoad, start: float = 0.0) -> None:
    # Like the air conditioner seen live: +0.25 kWh every 8-9 minutes (~1.8 kW).
    for i, kwh in enumerate((115.0, 115.25, 115.5)):
        load.observe_counter(kwh, start + i * 500)


def test_power_from_counter_steps_and_fading_out() -> None:
    load = ExcludedLoad()
    load.observe_counter(115.0, 0)
    assert load.power(100) == 0  # one reading: nothing measured yet
    _counter_run(load)
    assert load.power(1000) == pytest.approx(1800)
    assert load.power(1300) == pytest.approx(1800)  # within the step interval: keep the estimate
    assert load.power(2000) == pytest.approx(900)  # no step for 1000 s: at most 0.25 kWh / 1000 s
    load.observe_counter(115.5, 2100)  # an equal reading is no step
    assert load.power(2100) == pytest.approx(0.25 * 3_600_000 / 1100)


def test_climate_mode_and_action_switch_at_once() -> None:
    load = ExcludedLoad(blocked_modes=("heat",), has_climate=True)
    load.observe_climate("heat", "heating", 0)
    _counter_run(load)
    assert load.power(1000) == pytest.approx(1800)
    load.observe_climate("heat", "idle", 1010)
    assert load.power(1010) == 0  # stopped: no waiting for the counter
    load.observe_climate("heat", "heating", 3000)
    assert load.power(3000) == pytest.approx(1800)  # start: power of the previous run
    load.observe_counter(115.75, 3450)  # first step measured from the start, not from the idle time
    assert load.power(3450) == pytest.approx(2000)
    load.observe_climate("cool", "cooling", 3500)
    assert load.power(3500) == 0  # cooling may come from the battery
    assert not load.active()


def test_without_climate_always_active_and_counter_reset_is_reference() -> None:
    load = ExcludedLoad()
    assert load.active()
    _counter_run(load)
    load.observe_counter(0.1, 1100)  # counter reset
    assert load.power(1100) == pytest.approx(1800)  # keeps the estimate, fades from the reset
    load.observe_counter(0.35, 1110)  # too close: noise, not a measurement
    assert load.power(1110) <= 4000


def test_exclusion_never_exceeds_the_house_demand() -> None:
    # Delivering 760 W, 300 W import: demand 1060 W.
    assert exclusion_for_controller(500, 300, -760) == 500
    assert exclusion_for_controller(2000, 300, -760) == 1060
    # Charging from solar: no demand, the surplus is untouched.
    assert exclusion_for_controller(2000, -200, 500) == 0


def test_energy_total_counts_only_while_excluded() -> None:
    load = ExcludedLoad(blocked_modes=("heat",), has_climate=True)
    load.observe_counter(10.0, 0)
    load.observe_climate("heat", "heating", 0)
    load.observe_counter(10.25, 500)
    load.observe_climate("cool", "cooling", 600)
    load.observe_counter(10.5, 1000)  # cooling: may come from the battery
    assert load.energy_total == pytest.approx(0.25)


def test_solar_for_the_planner_with_an_excluded_load() -> None:
    from datetime import UTC, datetime

    from zephyr_core.forecast_plan import HorizonSlot, solar_for_planner

    def slot(solar: float, excluded: float) -> HorizonSlot:
        return HorizonSlot(datetime(2026, 11, 26, tzinfo=UTC), 0.1, 0.3, 0.3, 0.2, solar, False, excluded)

    # Rest of the house 0.2 kWh, air conditioner 0.4 kWh in this quarter.
    assert solar_for_planner(slot(0.1, 0.4)) == pytest.approx(0.1)  # all solar for the rest
    assert solar_for_planner(slot(0.5, 0.4)) == pytest.approx(0.2)  # rest covered, no surplus for the battery
    assert solar_for_planner(slot(0.9, 0.4)) == pytest.approx(0.5)  # surplus once the air conditioner is covered
    assert solar_for_planner(slot(0.5, 0.0)) == pytest.approx(0.5)


def test_history_hour_and_blocked_share() -> None:
    from datetime import UTC, datetime, timedelta

    from zephyr_core.load_profile import HourEnergy, blocked_share, profile_from_history

    t0 = datetime(2026, 11, 25, 12, tzinfo=UTC)
    hour = HourEnergy(t0, import_kwh=2.5, export_kwh=0.0, solar_kwh=0.3, battery_kwh=0.0, excluded_kwh=1.8)
    assert hour.house_kwh == pytest.approx(1.0)
    # The air conditioners: a plain mean, from the first hour.
    assert profile_from_history([hour], excluded=True).expected("workday", 12) == pytest.approx(1.8)
    # Other consumers (OPDRACHT-onregelmatige-verbruiker-niet-voorspellen §2): one hour is no
    # pattern yet; three days are. They are not in the air conditioners' profile.
    rare = dataclasses.replace(hour, rare_kwh=1.8)
    assert profile_from_history([rare], rare=True).expected("workday", 12) == 0.0
    assert profile_from_history([rare], excluded=True).expected("workday", 12) == 0.0
    days = [HourEnergy(t0 - timedelta(days=d), 2.5, 0.0, 0.3, 0.0, excluded_kwh=1.8, rare_kwh=1.8) for d in (0, 1, 2)]
    assert profile_from_history(days, rare=True).expected("workday", 12) == pytest.approx(1.8)
    changes = [(t0 - timedelta(hours=1), "heat"), (t0 + timedelta(minutes=45), "off")]
    assert blocked_share(changes, t0, t0 + timedelta(hours=1), ["heat"]) == pytest.approx(0.75)
    assert blocked_share(changes, t0, t0 + timedelta(hours=1), ["cool"]) == 0


def test_a_unit_that_is_off_uses_nothing_whatever_its_meter_says() -> None:
    # Two indoor units on one outdoor unit: each current sensor reports the outdoor unit (6-12).
    load = ExcludedLoad(("heat",), has_climate=True)
    load.set_meter("power")
    load.observe_meter(300.0, 0.0)
    load.observe_climate("off", "off", 0.0, "airco_2")
    assert load.used_power(1.0) == 0.0
    load.observe_climate("heat", "heating", 2.0, "airco_2")
    assert load.used_power(3.0) == pytest.approx(300.0)


def test_without_a_climate_the_meter_counts() -> None:
    load = ExcludedLoad(("heat",), has_climate=False)
    load.set_meter("power")
    load.observe_meter(300.0, 0.0)
    assert load.used_power(1.0) == pytest.approx(300.0)


# Issue #458: a charge point of 11 kW was capped at 4 kW.


def test_a_measured_charge_point_is_not_capped() -> None:
    from zephyr_core.excluded_load import power_limit

    connection = 3 * 25 * 230.0
    load = ExcludedLoad(max_power=power_limit(["ev"], connection), sanity_power=connection)
    load.set_meter("power")
    load.observe_meter(10_800, 0)
    assert load.used_power(1) == pytest.approx(10_800)
    assert load.power(1) == pytest.approx(10_800)
    # Deducted up to the house demand: P1 11 000 W with the battery delivering 0 → 10 800 W out.
    assert exclusion_for_controller(load.power(1), 11_000, 0) == pytest.approx(10_800)


def test_a_nonsense_meter_value_is_not_taken() -> None:
    connection = 3 * 25 * 230.0
    load = ExcludedLoad(blocked_modes=("heat",), sanity_power=connection)
    load.set_meter("power")
    load.observe_meter(1_500, 0)
    assert load.used_power(1) == pytest.approx(1_500)
    load.observe_meter(50_000, 10)
    assert load.used_power(11) == pytest.approx(1_500)  # the last good value, not 50 kW
    assert load.used_power(400) < 50_000  # after the hold: the counter (nothing counted: 0)


def test_a_charge_point_with_only_a_counter_is_estimated_above_4_kw() -> None:
    from zephyr_core.excluded_load import power_limit

    load = ExcludedLoad(max_power=power_limit(["ev"], 3 * 25 * 230.0))
    for i in range(4):
        load.observe_counter(100.0 + 0.18 * i, i * 60.0)  # 0.18 kWh per minute
    assert load.power(180) == pytest.approx(10_800)


def test_power_limits_per_kind() -> None:
    from zephyr_core.excluded_load import power_limit

    assert power_limit(["airco"]) == 4000
    assert power_limit(["heat_pump"]) == 8000
    assert power_limit(["ev"]) == 22_000
    assert power_limit(["ev"], 1 * 35 * 230.0) == pytest.approx(8050)  # one phase of 35 A
    assert power_limit(["other"], 3 * 25 * 230.0) == pytest.approx(17_250)
    assert power_limit(["other"]) == 4000
    assert power_limit(["airco", "heat_pump"]) == 8000  # a shared meter: the highest


def test_aligner_follows_a_charge_point_beyond_4_kw() -> None:
    from zephyr_core.excluded_load import ExclusionAligner

    aligner = ExclusionAligner()
    aligner.max_w = 22_000
    for t in range(0, 20):
        aligner.update(float(t), 0.0, 400.0)  # the house before the start
    # The P1 jumps by 11 kW; the meter lags and shows only 200 W for a few seconds.
    out = [aligner.update(20.0 + t, 200.0, 11_400.0) for t in range(6)]
    assert out[-1] == pytest.approx(11_000)


def test_running_needs_power_without_a_climate() -> None:
    """OPDRACHT-niet-uit-accu-aan-zonder-vermogen: without a climate a load is always ``active``,
    but it only ``running`` when its meter shows power (a stand-by is not running)."""
    charger = ExcludedLoad(has_climate=False)
    charger.set_meter("power")
    charger.observe_meter(0.0, 10.0)
    assert charger.active() and not charger.running(10.0)
    charger.observe_meter(1.3, 20.0)  # stand-by
    assert not charger.running(20.0)
    charger.observe_meter(7400.0, 30.0)
    assert charger.running(30.0)


def test_running_without_a_meter_follows_the_counter() -> None:
    quooker = ExcludedLoad(has_climate=False)
    assert not quooker.running(0.0)
    quooker.observe_counter(10.0, 0.0)
    quooker.observe_counter(10.05, 300.0)
    assert quooker.running(400.0)
    assert not quooker.running(300.0 + 901.0)


def test_running_with_a_climate_is_the_mode() -> None:
    airco = ExcludedLoad(has_climate=True)
    airco.set_meter("power")
    airco.observe_climate("heat", "heating", 0.0)
    airco.observe_meter(0.0, 1.0)
    assert airco.running(1.0)  # the mode counts, as before
    airco.observe_climate("off", "off", 2.0)
    assert not airco.running(2.0)


def test_a_stand_by_is_no_load_to_keep_out_of_the_battery() -> None:
    """OPDRACHT-quooker-1w-en-pass2-geen-set §3.1: a Quooker at 1 W counts as 0 (it flipped between
    "outside the battery: 1 W" and not each few seconds); a real use still counts."""
    from zephyr_core.excluded_load import ExcludedLoads

    load = ExcludedLoad(has_climate=False)
    load.set_meter("power")
    loads = ExcludedLoads([("quooker", load)])
    load.observe_meter(1.0, 0.0)
    assert loads.power(1.0) == 0.0
    load.observe_meter(2200.0, 2.0)
    assert loads.power(3.0) == pytest.approx(2200.0)


def test_extra_power_meters_add_up_and_the_power_factor_is_not_learned_from_them() -> None:
    """#888: the main meter plus the extra meters; only extra meters also count; with more counters
    or meters the power factor of a current meter stays as it is."""
    from zephyr_core.excluded_load import METER_HOLD, PF_START, ExcludedLoad

    load = ExcludedLoad(combined=True)
    assert load.measured_power(0.0) is None
    load.observe_extra("heater", 2400.0, 0.0)
    assert load.measured_power(1.0) == 2400.0 and load.power_source(1.0) == "power" and load.running(1.0)
    load.set_meter("current")
    load.observe_meter(4.0, 1.0)
    assert load.measured_power(2.0) == pytest.approx(2400.0 + 4.0 * 230.0 * PF_START)
    load.observe_extra("heater", None, 10.0)
    assert load.measured_power(10.0 + METER_HOLD + 1) == pytest.approx(4.0 * 230.0 * PF_START)
    for t, kwh in ((20.0, 1.0), (400.0, 1.5), (800.0, 2.0)):
        load.observe_counter(kwh, t)
    assert load.power_factor == PF_START
    assert load.extra_power(900.0) == {"heater": None}
