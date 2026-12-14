"""OPDRACHT-na-herstart-ha-bevroren-rapport-geen-set: a frozen report with ``pass`` 2 after a restart."""

from __future__ import annotations

from dataclasses import replace

from conftest import load_fixture
from sim.device import SimSet
from zephyr_core.engine import Mode, ReasonCode, SetView, ZephyrEngine
from zephyr_core.settings import Settings
from zephyr_core.zensdk import parse_report


def _frozen() -> dict:
    """The report of 09:05 UTC: 2069 W to the house with packs 0 and 32 W of solar, ``pass`` 2."""
    data = load_fixture("deliver_760")
    data["properties"].update(
        {
            "outputHomePower": 2069,
            "gridInputPower": 0,
            "packInputPower": 0,
            "outputPackPower": 0,
            "solarInputPower": 32,
            "gridOffPower": 0,
            "pass": 2,
            "outputLimit": 0,
            "gridOffMode": 2,
        }
    )
    return data


def test_an_impossible_balance_is_a_frozen_report_and_no_bypass() -> None:
    report = parse_report(_frozen())
    assert report.stale_power and report.pass_value == 2
    assert not report.bypass  # usable: ZEPHYR writes again
    assert report.battery_power_ac == 0  # from the packs, not −2069


def test_a_real_bypass_with_solar_stays_one() -> None:
    data = _frozen()
    data["properties"].update({"pass": 1, "outputHomePower": 400, "solarInputPower": 420})
    report = parse_report(data)
    assert report.bypass and not report.stale_power


def test_the_frozen_set_gets_the_plan_s_command() -> None:
    """15 min of the same report: the set is used and written to, the reason is not ``no_set``."""
    eng = ZephyrEngine(Settings(), Mode.ZERO_METER)
    eng.set_live(True, 0.0, [])
    rep = replace(
        SimSet(soc=63).report(0),
        **{
            f: getattr(parse_report(_frozen()), f)
            for f in ("stale_power", "pass_value", "bypass", "battery_power_ac", "ac_exchange", "solar_power", "output_home_power")
        },
    )
    written = []
    for t in range(0, 900, 5):
        eng.p1_reported(float(t), 1500.0)
        r = eng.step(float(t), [SetView("0", 1, rep, True)])
        assert r.reason.code is not ReasonCode.NO_SET
        written.extend(r.commands)
    assert written
    view = eng.bypass_view("0")
    assert view is not None and view["stale_power_s_24h"] > 800 and view["pass"][-1]["value"] == 2


def test_after_resuming_the_first_command_is_written_once_in_bypass() -> None:
    """§4: a set reporting ``pass`` without a reason ZEPHYR knows (socket off, little solar)."""
    eng = ZephyrEngine(Settings(), Mode.ZERO_METER)
    rep = replace(SimSet(soc=63).report(0), bypass=True, pass_value=2, solar_power=10.0, grid_off_mode=2)
    view = SetView("0", 1, rep, True)
    eng.set_live(True, 0.0, [view])
    eng.after_resume(0.0)
    written = []
    for t in range(0, 120, 5):
        eng.p1_reported(float(t), 1500.0)
        written.extend(eng.step(float(t), [view]).commands)
    assert written and [n["why"] for n in eng.bypass_nudges] == ["resume"]
