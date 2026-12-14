"""OPDRACHT-mix-pv-in-ac-poort (a, c): a SolarFlow Mix with an inverter on its PV-IN AC port."""

from __future__ import annotations

import pytest

from conftest import load_fixture
from zephyr_core.zensdk import parse_report


def _mix(**props: int) -> dict:
    data = load_fixture("deliver_760")
    data["product"] = "solarFlow4000MixAC+"
    base = {"outputHomePower": 0, "gridInputPower": 0, "outputPackPower": 0, "packInputPower": 0, "solarInputPower": 0, "gridOffPower": 0}
    data["properties"].update({**base, "pvacSwitch": 1, "acCouplingState": 32787, **props})
    return data


def test_solar_passing_through_to_the_house() -> None:
    """Live 11-12: ZEPHYR sends 560 W out, the packs give 30 W: the rest is the inverter on the port."""
    report = parse_report(_mix(outputHomePower=560, packInputPower=30))
    assert report.ac_pv_switch == 1 and report.ac_coupling_state == 32787
    assert report.ac_pv_power == pytest.approx(560 - 30, abs=0.5)
    assert report.ac_exchange == -560 and report.pack_power_ac == -30  # the packs alone


def test_solar_charging_the_packs_without_the_grid() -> None:
    report = parse_report(_mix(outputPackPower=600))
    assert report.ac_pv_power == pytest.approx(600, abs=0.5)
    # Charging from the grid only: no AC solar (the loss is within the dead band).
    grid = parse_report(_mix(gridInputPower=630, outputPackPower=600))
    assert grid.ac_pv_power == 0.0


def test_closed_port_and_a_set_without_one() -> None:
    closed = parse_report(_mix(pvacSwitch=0, outputHomePower=400, packInputPower=420))
    assert closed.ac_pv_switch == 0 and closed.ac_pv_power == 0.0
    plain = load_fixture("deliver_760")
    plain["properties"].pop("pvacSwitch", None)
    report = parse_report(plain)
    assert report.ac_pv_switch is None and report.ac_pv_power is None


def test_full_power_delivery_is_no_ac_solar() -> None:
    """mix-4000 §2, 14-12: delivering 4000 W (``packInputPower`` on the AC side) left ±200 W of
    false AC solar with the old 0.95; with the port closed there is none at all."""
    closed = parse_report(_mix(pvacSwitch=0, outputHomePower=4000, packInputPower=4000))
    assert closed.ac_pv_power == 0.0
    open_ = parse_report(_mix(outputHomePower=4000, packInputPower=4000))
    assert open_.ac_pv_power == 0.0
