"""What the off-grid socket uses is not charging (OPDRACHT-offgrid-niet-als-laden §5)."""

from __future__ import annotations

import pytest

from conftest import load_fixture
from zephyr_core.models import SetStatus
from zephyr_core.totals import SetSnapshot, compute_totals
from zephyr_core.zensdk import derive_status, parse_report


def test_a_fridge_fed_from_the_grid_through_the_set_is_not_charging() -> None:
    r = parse_report(load_fixture("ac_plus_offgrid_passthrough"))
    assert r.ac_exchange == pytest.approx(80)  # the P1 sees it
    assert r.battery_power_ac == pytest.approx(0)
    assert derive_status(r, 10, 100) is not SetStatus.CHARGING
    assert r.charge_power_ac == 0  # the charged counter (outputPackPower) does not count it


def test_the_socket_fed_from_the_battery_is_delivering() -> None:
    r = parse_report(load_fixture("ac_plus_offgrid_delivering"))
    assert r.ac_exchange == pytest.approx(-500)
    assert r.battery_power_ac == pytest.approx(-580)
    assert derive_status(r, 10, 100) is SetStatus.DISCHARGING


def test_a_negative_offgrid_power_is_not_subtracted() -> None:
    r = parse_report(load_fixture("ac_plus_offgrid_feeding_in"))
    assert r.offgrid_power == 0  # read as 0: something feeds in, nothing is used
    assert r.battery_power_ac == pytest.approx(r.ac_exchange)
    assert r.ac_exchange == pytest.approx(300)


def test_totals_show_the_battery_not_the_socket() -> None:
    """The flow: house use = P1 − battery, so the fridge stays house use (80 W), not charging."""
    r = parse_report(load_fixture("ac_plus_offgrid_passthrough"))
    t = compute_totals([SetSnapshot(report=r, capacity_kwh=5.76, online=True)], 0.0)
    assert t.power == pytest.approx(0) and t.charge_power == pytest.approx(0)
    p1 = 80.0 + 300.0  # the house wiring uses 300 W, the set passes 80 W through
    assert p1 - t.power == pytest.approx(380)  # house use in the flow includes the fridge


def test_inflow_through_the_socket_is_solar_at_the_set() -> None:
    """28-12: an inverter on the off-grid socket of a 2400 AC+ (``gridOffPower`` −150): solar at
    the set, like its own DC solar, not house use or grid charging."""
    r = parse_report(load_fixture("ac_plus_offgrid_feeding_in"))
    assert r.offgrid_inflow == pytest.approx(150)
    assert r.solar_power == pytest.approx(150)
    assert r.ac_exchange == pytest.approx(300)  # what the P1 sees stays the grid's part
    t = compute_totals([SetSnapshot(report=r, capacity_kwh=5.76, online=True)], 0.0)
    assert t.solar_power == pytest.approx(150)


def test_a_small_negative_is_no_inflow() -> None:
    data = load_fixture("ac_plus_offgrid_feeding_in")
    data["properties"]["gridOffPower"] = -20
    r = parse_report(data)
    assert r.offgrid_inflow == 0 and r.solar_power == 0


def test_inflow_passed_to_the_house_is_no_frozen_report() -> None:
    """A full set passing the socket's inverter on to the house: out to the house is more than
    packs, DC solar and grid give, which looked like a frozen report."""
    data = load_fixture("ac_plus_offgrid_feeding_in")
    data["properties"].update(gridOffPower=-800, outputHomePower=780, gridInputPower=0, outputPackPower=0, packInputPower=0)
    r = parse_report(data)
    assert not r.stale_power
    assert r.solar_power == pytest.approx(800)
    assert r.ac_exchange == pytest.approx(-780)
