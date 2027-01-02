"""Engine: modes, safety, write rules (single steps, without the simulator)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import pytest

from conftest import load_fixture
from zephyr_core.engine import Action, Mode, ReasonCode, SetView, StepResult, ZephyrEngine, recharge_power
from zephyr_core.planner import Action as PlanAction
from zephyr_core.settings import Settings, SettingsError
from zephyr_core.zensdk import parse_report


def _view(fixture: str = "deliver_760", online: bool = True) -> SetView:
    return SetView("a", 1, parse_report(load_fixture(fixture)), online)


def test_after_start_wait_for_p1_without_touching_the_sets() -> None:
    e = ZephyrEngine()
    r = e.step(0, [_view()])
    assert r.reason.code is ReasonCode.P1_MISSING
    assert r.action is Action.HOLD
    assert r.commands == ()
    assert "netmeter" in r.reason.text("nl")
    e.p1_reported(5, 300)
    assert e.step(5, [_view()]).reason.code is not ReasonCode.P1_MISSING


def test_without_p1_sets_go_to_standby_with_clear_reason() -> None:
    e = ZephyrEngine()
    e.step(0, [_view()])
    r = e.step(61, [_view()])
    assert r.reason.code is ReasonCode.P1_MISSING
    assert r.action is Action.STANDBY
    assert [c.kind for c in r.commands if c.kind != "soc_limits"] == ["standby"]


def test_soc_limits_are_aligned_once() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    e.p1_reported(0, 0)
    first = e.step(0, [_view()])
    assert [c.props for c in first.commands if c.kind == "soc_limits"] == [{"minSoc": 100, "socSet": 950, "smartMode": 0}]
    e.p1_reported(2, 0)
    assert not [c for c in e.step(2, [_view()]).commands if c.kind == "soc_limits"]


def test_soc_limits_not_reported_are_written_again() -> None:
    """Audit #1: SOC limits the set does not report after LIMITS_RETRY_S are written again, at
    most LIMITS_TRIES times in a row, then after LIMITS_PAUSE_S; reported limits end it."""
    from zephyr_core.engine import LIMITS_PAUSE_S, LIMITS_RETRY_S, LIMITS_TRIES

    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))

    def limits_at(t: float, view: SetView | None = None) -> bool:
        e.p1_reported(t, 0)
        return any(c.kind == "soc_limits" for c in e.step(t, [view or _view()]).commands)

    assert limits_at(0)
    assert not limits_at(LIMITS_RETRY_S - 1)
    t = 0.0
    for _ in range(LIMITS_TRIES - 1):
        t += LIMITS_RETRY_S
        assert limits_at(t)
    assert not limits_at(t + LIMITS_RETRY_S)
    assert not limits_at(t + LIMITS_PAUSE_S - 1)
    assert limits_at(t + LIMITS_PAUSE_S)
    reported = copy.deepcopy(load_fixture("deliver_760"))
    reported["properties"].update(minSoc=100, socSet=950)
    done = SetView("a", 1, parse_report(reported), True)
    assert not limits_at(t + LIMITS_PAUSE_S + LIMITS_RETRY_S, done)
    assert not limits_at(t + 2 * LIMITS_PAUSE_S, done)


def test_offline_set_gets_no_commands() -> None:
    e = ZephyrEngine()
    e.p1_reported(0, 500)
    r = e.step(0, [_view(online=False)])
    assert r.commands == ()
    assert r.reason.code is ReasonCode.NO_SET


def test_standby_mode() -> None:
    e = ZephyrEngine(mode=Mode.STANDBY)
    e.p1_reported(0, 500)
    r = e.step(0, [_view()])
    assert r.action is Action.STANDBY and r.setpoint == 0


def test_fast_discharge_uses_full_power() -> None:
    e = ZephyrEngine(mode=Mode.FAST_DISCHARGE)
    r = e.step(0, [_view()])
    assert r.setpoint == -2400
    power = next(c for c in r.commands if c.kind == "power")
    assert power.props["outputLimit"] == 2400


def test_temperature_blocks_charging() -> None:
    data = load_fixture("charge_2400")
    for p in data["packData"]:
        p["maxTemp"] = 2731 + 600  # 60 °C
    e = ZephyrEngine(mode=Mode.FAST_CHARGE)
    r = e.step(0, [SetView("a", 1, parse_report(data), True)])
    assert r.setpoint == 0
    assert r.reason.code is ReasonCode.TEMPERATURE


def test_settings_validation() -> None:
    with pytest.raises(SettingsError):
        Settings(min_soc=60).validated()
    with pytest.raises(SettingsError):
        Settings().with_changes(max_soc=101)
    with pytest.raises(SettingsError):
        Settings().with_changes(unknown=1)
    assert Settings().with_changes(min_soc=20).min_soc == 20


def test_p1_interval_measured_on_new_values() -> None:
    # An integration that re-reports the same value every 0.4 s for a meter with a new value every 10 s.
    e = ZephyrEngine()
    t = 0.0
    value = 800.0
    while t < 120:
        if round(t * 10) % 100 == 0:
            value = 800.0 + (t % 20)  # new meter value every 10 s
        e.p1_reported(t, value)
        t = round(t + 0.4, 1)
    r = e.step(t, [_view()])
    assert r.p1_interval is not None and 9.0 <= r.p1_interval <= 11.0


def _view_battery(deliver: int) -> SetView:
    data = copy.deepcopy(load_fixture("deliver_760"))
    data["properties"]["outputHomePower"] = deliver
    data["properties"]["packInputPower"] = deliver
    return SetView("a", 1, parse_report(data), True)


def test_one_decision_per_p1_sample() -> None:
    # Shadow mode: the battery measurement moves between P1 samples, but without a
    # new P1 value nothing new is known, so the setpoint stays.
    e = ZephyrEngine()
    e.controller.trust_commands = False
    first = 0
    for t in range(0, 30, 3):
        e.p1_reported(t, 800 + t)  # new meter value every 3 s
        first = e.step(t, [_view_battery(760)]).setpoint
    # The integration re-reports the same value before the next meter value; the
    # battery measurement meanwhile moves. Steps 2.5 s later (past the minimum step).
    e.p1_reported(29.0, 827)
    e.p1_reported(29.5, 827)
    assert e.step(29.5, [_view_battery(460)]).setpoint == first
    e.p1_reported(30.0, 840)  # new value: now it decides again
    assert e.step(30.0, [_view_battery(460)]).setpoint != first


def test_reason_stays_full_between_decisions() -> None:
    # Seen in shadow mode: a full battery with solar surplus alternated between "full" and "demand too small".
    data = copy.deepcopy(load_fixture("charge_2400"))
    data["properties"]["electricLevel"] = 98
    for pack in data["packData"]:
        pack["socLevel"] = 98
    view = SetView("a", 1, parse_report(data), True)
    e = ZephyrEngine(Settings(max_soc=95))
    e.controller.trust_commands = False
    reasons = set()
    for t in range(40):
        e.p1_reported(t, -1300 + (t % 3) * 10)
        reasons.add(e.step(t + 0.5, [view]).reason.code)
    assert reasons == {ReasonCode.FULL}


def test_full_under_plan_hold_keeps_the_plan_reason() -> None:
    """28-12: plan H, the battery full, a small surplus going up and down: the log flipped every
    minute between "full" and "plan: holding". The plan's reason holds."""
    data = copy.deepcopy(load_fixture("charge_2400"))
    data["properties"].update(electricLevel=99, gridInputPower=0, outputPackPower=0)
    for pack in data["packData"]:
        pack["socLevel"] = 99
    view = SetView("a", 1, parse_report(data), True)
    e = ZephyrEngine(Settings(min_soc=10, max_soc=99), Mode.FORECAST)
    e.controller.trust_commands = False
    reasons = set()
    for t in range(0, 240, 2):
        e.p1_reported(float(t), -150.0 if (t // 20) % 2 else 120.0)  # surplus on and off
        reasons.add(e.step(t + 0.5, [view], plan_action=PlanAction.HOLD).reason.code)
    assert reasons == {ReasonCode.PLAN_HOLD}


def test_fault_level_without_error_does_not_block() -> None:
    # A 2400 AC+ at 100 % reported faultLevel 2 with is_error 0; ZEPHYR must still be able to deliver.
    report = parse_report(load_fixture("ac_plus_full_fault_level"))
    assert report.fault_level == 2
    assert not report.fault
    e = ZephyrEngine()
    for t in range(0, 30, 3):
        e.p1_reported(t, 600 + t)
        r = e.step(t, [SetView("a", 1, report, True)])
    assert r.reason.code is not ReasonCode.NO_SET
    assert r.setpoint < 0


def test_silent_balanced_grid_is_not_stale() -> None:
    # A P1 sensor that only reports changes stays silent at exactly 0 W; the setpoint holds.
    e = ZephyrEngine()
    for t in range(0, 20):
        e.p1_reported(t, 600 - t * 30 if t < 20 else 0)
        e.step(t, [_view()])
    e.p1_reported(20, 0.0)
    held = e.step(20, [_view()])
    for t in range(21, 50):
        r = e.step(t, [_view()])
        assert r.reason.code is not ReasonCode.P1_STALE
        assert r.setpoint == held.setpoint
    assert e.step(52, [_view()]).reason.code is ReasonCode.P1_STALE


def test_silent_unbalanced_grid_is_stale() -> None:
    e = ZephyrEngine()
    for t in range(0, 20):
        e.p1_reported(t, 600 + t)
        e.step(t, [_view()])
    assert e.step(19 + 11, [_view()]).reason.code is ReasonCode.P1_STALE


def _deliver_2400(ac_status: int = 1, output_limit: int = 2400) -> SetView:
    raw = copy.deepcopy(load_fixture("deliver_2400_export_blocked"))
    raw["properties"].update({"acMode": 2, "outputLimit": output_limit, "inputLimit": 0, "smartMode": 1, "acStatus": ac_status})
    return SetView("a", 1, parse_report(raw), True)


def test_refresh_skipped_when_set_reports_same_command() -> None:
    e = ZephyrEngine(mode=Mode.FAST_DISCHARGE)
    assert any(c.kind == "power" for c in e.step(0, [_deliver_2400()]).commands)
    assert not [c for c in e.step(30, [_deliver_2400()]).commands if c.kind == "power"]
    # After 60 s a refresh is due, but the set already reports 2400 W delivering.
    assert not [c for c in e.step(61, [_deliver_2400()]).commands if c.kind == "power"]
    counts = e.counters(61)["a"]
    assert counts["ram_24h"] == 1 and counts["skipped_24h"] == 1


def test_refresh_sent_when_set_reports_other_limit() -> None:
    e = ZephyrEngine(mode=Mode.FAST_DISCHARGE)
    e.step(0, [_deliver_2400(output_limit=760)])
    r = e.step(61, [_deliver_2400(output_limit=760)])
    assert [c.props["outputLimit"] for c in r.commands if c.kind == "power"] == [2400]
    assert e.counters(61)["a"]["ram_24h"] == 2


def test_counters_flash_and_relay() -> None:
    e = ZephyrEngine(mode=Mode.STANDBY)
    e.step(0, [_deliver_2400(ac_status=1)])
    e.step(10, [_deliver_2400(ac_status=0)])
    e.step(20, [_deliver_2400(ac_status=2)])
    counts = e.counters(20)["a"]
    assert counts["flash_24h"] >= 1  # standby (and possibly SOC limits)
    assert counts["relay_24h"] == 2 and counts["relay_1h"] == 2
    later = e.counters(20 + 2 * 3600)["a"]
    assert later["relay_1h"] == 0 and later["relay_24h"] == 2
    assert e.counters(20 + 25 * 3600)["a"]["relay_24h"] == 0


def _view_charging(charge: int) -> SetView:
    data = copy.deepcopy(load_fixture("charge_2400"))
    data["properties"]["gridInputPower"] = charge
    data["properties"]["outputPackPower"] = charge
    data["properties"]["outputHomePower"] = 0
    data["properties"]["electricLevel"] = 60
    for pack in data["packData"]:
        pack["socLevel"] = 60
    return SetView("a", 1, parse_report(data), True)


def test_step_filter_does_not_hold_while_charging() -> None:
    # Seen live at noon: a cloud (or a load) turned -1.3 kW export into +2.2 kW import while
    # the battery charged from solar. Holding the step would raise the charge setpoint and
    # charge from the grid; while charging the controller must see the rise at once.
    e = ZephyrEngine()
    e.controller.trust_commands = False
    view = _view_charging(1200)
    before = 0
    for t in range(0, 21):
        e.p1_reported(t, -500.0 - (t % 2) * 10)  # a meter that reports every second
        before = e.step(t, [view]).setpoint
    assert before > 1200  # charging more with the export
    e.p1_reported(22.0, 1500.0)  # past the minimum step interval
    r = e.step(22.0, [view])
    assert e.grid_filter.holding  # the filter saw a step ...
    assert r.setpoint < 1200  # ... but charging goes down right away (held: ~1670 W, from the grid)


def test_shadow_setpoint_follows_battery_when_balanced() -> None:
    # Seen at a tester: another system kept the grid at +25 W with the set delivering 150 W,
    # while ZEPHYR (shadow) kept showing -410 W from an earlier step.
    e = ZephyrEngine()
    e.controller.trust_commands = False
    for t in range(0, 12, 2):
        e.p1_reported(t, 300.0 + t)  # grid +300 W, set delivers 150 W: ZEPHYR wants more
        e.step(t, [_view_battery(150)])
    assert e.step(12, [_view_battery(150)]).setpoint <= -400
    r = None
    for t in range(14, 40, 2):
        e.p1_reported(t, 25.0 + (t % 4))  # the other system balanced the grid
        r = e.step(t, [_view_battery(150)])
    assert r is not None
    assert r.setpoint == -150
    assert not [c for c in r.commands if c.kind == "power"]


def test_no_relay_count_without_ac_status() -> None:
    # The SolarFlow 2400 AC+ does not report acStatus: unknown, not 0.
    raw = copy.deepcopy(load_fixture("deliver_760"))
    raw["properties"].pop("acStatus", None)
    view = SetView("a", 1, parse_report(raw), True)
    e = ZephyrEngine()
    e.p1_reported(0, 100.0)
    e.step(0, [view])
    counts = e.counters(1)["a"]
    assert "relay_24h" not in counts and "ram_24h" in counts


def test_refresh_tolerates_unrounded_limit_of_other_system() -> None:
    # Shadow mode at a tester: the current system wrote 296 W, ZEPHYR's setpoint was 300 W.
    from zephyr_core.engine import _report_matches

    report = _deliver_2400(output_limit=296).report
    assert report is not None
    assert _report_matches(report, -300)
    assert not _report_matches(report, -320)


def test_small_changes_wait_for_the_refresh() -> None:
    from zephyr_core.engine import _SetState

    e = ZephyrEngine()
    state = _SetState(last_power=-180, last_sent_at=0.0)
    assert not e._should_send(state, -170, 5)  # 10 W: meter noise
    assert not e._should_send(state, -200, 5)  # 20 W
    assert e._should_send(state, -210, 5)  # 30 W
    assert e._should_send(state, -170, 60)  # refresh carries the latest setpoint
    assert e._should_send(state, 0, 0.5)  # stopping is never held back


def test_going_live_takes_over_without_step_to_zero() -> None:
    # B35 / PLAN-M4b §2.3: the set delivers 760 W; going live must not first write 0 W.
    e = ZephyrEngine()
    e.enable_twin()
    for t in range(0, 6, 2):
        e.p1_reported(t, 20.0 + t)
        e.step(t, [_view()])
    e.set_live(True, 6, [_view()])
    assert not e.twin_enabled
    e.p1_reported(7, 25.0)
    r = e.step(7, [_view()])
    powers = [c.props for c in r.commands if c.kind == "power"]
    assert r.setpoint <= -700
    assert all(p.get("outputLimit", 0) >= 700 for p in powers)


def test_counters_survive_switching_live_and_back() -> None:
    # Seen 25-11 (0.5.4): every switch emptied the counters (33 writes, counter said 5), and with
    # them the flash safety net forgot its history.
    from zephyr_core.settings import Settings

    e = ZephyrEngine(Settings().with_changes(flash_limit_hour=2))
    e.enable_twin()
    e.counters_record("a", "power", 1.0)
    e.counters_record("a", "standby", 2.0)
    e.counters_record("a", "standby", 3.0)
    e.set_live(True, 4, [_view()])
    e.set_live(False, 5, [_view()])
    c = e.counters(6)["a"]
    assert c["ram_24h"] == 1
    assert c["flash_24h"] == 2
    assert c["flash_standby_24h"] == 2
    e.set_mode(Mode.STANDBY, 9)
    r = e.step(10, [_view()])
    assert "standby" not in [cmd.kind for cmd in r.commands]  # still over the hourly flash limit


def test_flash_safety_net_uses_ram_instead_of_standby() -> None:
    # PLAN-M4b §2.7: after the flash limit, standby becomes 0 W in RAM.
    from zephyr_core.settings import Settings

    e = ZephyrEngine(Settings().with_changes(flash_limit_hour=2), mode=Mode.STANDBY)
    for i in range(2):
        e.counters_record("a", "standby", float(i))
    r = e.step(10, [_view()])
    kinds = [c.kind for c in r.commands]
    assert "standby" not in kinds
    assert any(c.kind == "power" and c.props.get("smartMode") == 1 for c in r.commands)
    assert e.counters(10)["a"]["flash_paused"] == 1
    assert e.counters(10)["a"]["flash_standby_24h"] == 2


def test_calibrating_or_bypass_set_gets_no_commands() -> None:
    # SPEC-basis §8: no 0 W and no standby while the set calibrates itself or is in bypass.
    from dataclasses import replace

    from sim.device import SimSet

    for flag in ("calibrating", "bypass"):
        for mode in (Mode.ZERO_METER, Mode.STANDBY):
            eng = ZephyrEngine(Settings(), mode)
            eng.set_live(True, 0.0, [])
            # Bypass with solar straight to the house: left alone (a bypass without solar: below).
            rep = replace(SimSet(soc=60).report(0), **{flag: True}, **({"solar_power": 400.0} if flag == "bypass" else {}))
            for t in range(400):
                eng.p1_reported(float(t), 300.0)
                r = eng.step(float(t), [SetView("0", 1, rep, True)])
                assert r.commands == (), (flag, mode, t, r.commands)


def _at_soc(soc: int, fixture: str = "standby") -> SetView:
    data = load_fixture(fixture)
    data["properties"]["electricLevel"] = soc
    return SetView("a", 1, parse_report(data), True)


@pytest.mark.parametrize("soc", [9, 5])
def test_recharge_starts_just_below_the_minimum(soc: int) -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    e.p1_reported(0, 300)
    r = e.step(0, [_at_soc(soc)])
    assert r.reason.code is ReasonCode.RECHARGE_MIN
    assert r.setpoint == 360  # 15 % of the set's 2400 W (audit 1.5)


@pytest.mark.parametrize(
    ("own_max", "power"),
    [(2400.0, 360), (3800.0, 570), (1200.0, 300), (200.0, 200), (0.0, 0)],
)
def test_the_recharge_power_follows_the_set(own_max: float, power: int) -> None:
    """Audit 1.5: a share of the set's own maximum, at least the old 300 W, never above the maximum."""
    assert recharge_power(Settings(), own_max) == power


def test_no_recharge_at_the_minimum() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    e.p1_reported(0, 300)
    r = e.step(0, [_at_soc(10)])
    assert r.reason.code is not ReasonCode.RECHARGE_MIN
    assert r.setpoint <= 0


def _grid_reverse(result) -> list[int]:  # type: ignore[no-untyped-def]
    return [c.props["gridReverse"] for c in result.commands if "gridReverse" in c.props]


def test_grid_reverse_follows_a_negative_export_price() -> None:
    """The fixture reports gridReverse 1 (export allowed)."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    e.p1_reported(0, 0)
    assert _grid_reverse(e.step(0, [_view()])) == []  # not managed
    e.p1_reported(2, 0)
    blocked = e.step(2, [_view()], export_blocked=True)
    assert _grid_reverse(blocked) == [2]
    assert len([c for c in blocked.commands if c.key == "a"]) == len({c.kind for c in blocked.commands if c.key == "a"})
    e.p1_reported(4, 0)
    assert _grid_reverse(e.step(4, [_view()], export_blocked=True)) == []  # sent, waiting for the report
    e.p1_reported(70, 0)
    assert _grid_reverse(e.step(70, [_view()], export_blocked=True)) == [2]  # still not taken after 60 s: again
    e.p1_reported(72, 0)
    assert _grid_reverse(e.step(72, [_view()], export_blocked=False)) == []  # the set already allows export


def test_grid_reverse_0_of_firmware_2_1_is_allowed_and_a_set_that_does_not_take_it_is_left() -> None:
    """MEET-report v2.1.0: firmware 2.1.0 reports gridReverse 0. Allowed is not written over it;
    blocking is, but after 3 writes the set did not take, ZEPHYR waits an hour."""
    import dataclasses

    from zephyr_core.engine import GRID_REVERSE_PAUSE
    from zephyr_core.models import GridReverse

    base = _view()
    view = dataclasses.replace(base, report=dataclasses.replace(base.report, grid_reverse=GridReverse.OFF))
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    e.p1_reported(0, 0)
    assert _grid_reverse(e.step(0, [view], export_blocked=False)) == []
    writes = []
    for t in range(2, 400, 2):
        e.p1_reported(float(t), 0)
        writes += [t for _ in _grid_reverse(e.step(float(t), [view], export_blocked=True))]
    assert len(writes) == 3 and writes[0] == 2  # tried three times, a minute apart
    assert e.grid_reverse_not_taken["a"]["reported"] == 0
    again = []
    for t in range(400, int(GRID_REVERSE_PAUSE) + 200, 10):
        e.p1_reported(float(t), 0)
        again += [t for _ in _grid_reverse(e.step(float(t), [view], export_blocked=True))]
    assert again and again[0] >= GRID_REVERSE_PAUSE  # after the pause: again


def test_grid_reverse_rides_along_with_a_power_command() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    e.p1_reported(0, 600)
    result = e.step(0, [_view()], export_blocked=True)
    assert [(c.kind, c.props["gridReverse"]) for c in result.commands] == [("power", 2)]  # one write, not two


def test_short_peak_left_to_the_grid_is_counted() -> None:
    """A 2 kW tap for 6 s while delivering: the step filter holds it, the engine counts it."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    view = _view()
    t = 0.0
    for _ in range(10):
        e.p1_reported(t, 100)
        e.step(t, [view])
        t += 1.0
    for _ in range(6):
        e.p1_reported(t, 2100)
        e.step(t, [view])
        t += 1.0
    for _ in range(5):
        e.p1_reported(t, 100)
        e.step(t, [view])
        t += 1.0
    assert e.grid_filter.holds == 1
    assert e.peak_kwh == pytest.approx(2.0 * 6 / 3600, rel=0.2)


def _virtual_after_step_of_other_controller(stepped: bool) -> tuple[float, dict[str, float] | None]:
    """DSMR 4: a P1 measurement every 10 s; the other controller steps 650 -> 570 W in between."""
    import dataclasses

    base = _view()
    e = ZephyrEngine()
    e.enable_twin()

    def view(watts: float) -> SetView:
        return dataclasses.replace(base, report=dataclasses.replace(base.report, battery_power_ac=watts, ac_exchange=watts))

    for t in range(0, 11):
        battery = -570.0 if stepped and t >= 4 else -650.0
        if t in (0, 10):
            e.p1_reported(float(t), -43.0 if t == 0 else 37.0)
        e.step(float(t), [view(battery)])
    assert e._p1_value is not None
    return e._p1_value, e.twin_alignment(10.5)


def test_virtual_p1_uses_the_battery_at_the_moment_of_the_measurement() -> None:
    # OPDRACHT-p1-profiel §7.2: seen 15:45:18 at a tester, measured -43 W, real battery 652 -> 569 W,
    # virtual P1 -158 W. The measurement that is used is 10 s old: pair it with the battery then.
    steady, _ = _virtual_after_step_of_other_controller(stepped=False)
    stepped, alignment = _virtual_after_step_of_other_controller(stepped=True)
    assert stepped == steady  # no jump from the other controller's step
    assert alignment == {"battery_real_at_p1": -650, "p1_age_s": 10.5}


def test_repeated_p1_value_keeps_the_moment_of_its_measurement() -> None:
    e = ZephyrEngine()
    e.enable_twin()
    e.p1_reported(0.0, 50.0)
    e.step(0.0, [_view()])
    e.p1_reported(5.0, 80.0)  # a new value: the meter interval becomes 5 s
    e.step(5.0, [_view()])
    e.p1_reported(6.0, 80.0)  # a repeat by the integration, not a new measurement
    e.step(7.0, [_view()])
    e.p1_reported(8.0, 80.0)
    alignment = e.twin_alignment(8.0)
    assert alignment is not None and alignment["p1_age_s"] == 3.0  # the measurement of t=5


def test_shadow_takeover_writes_nothing_to_the_sets_that_stand_still() -> None:
    """OPDRACHT-M7b-overname-historie: set 2 delivers 470 W (the other controller), 1 and 3 stand
    still. ZEPHYR takes set 2 over: no command to set 1 or 3, no standby for set 2."""
    import dataclasses

    from zephyr_core.models import AcMode

    base = parse_report(load_fixture("deliver_760"))
    idle = dataclasses.replace(
        base,
        battery_power_ac=0.0,
        ac_exchange=0.0,
        output_home_power=0.0,
        deliver_power_ac=0.0,
        output_limit=0,
        input_limit=0,
        smart_mode=0,
    )
    running = dataclasses.replace(
        base,
        battery_power_ac=-470.0,
        ac_exchange=-470.0,
        output_home_power=470.0,
        deliver_power_ac=470.0,
        output_limit=470,
        ac_mode=AcMode.DELIVER,
    )
    views = [
        SetView("1", 1, dataclasses.replace(idle, soc=72.0), True, capacity_kwh=3.84),
        SetView("2", 2, dataclasses.replace(running, soc=68.0), True, capacity_kwh=3.84),
        SetView("3", 3, dataclasses.replace(idle, soc=69.0), True, capacity_kwh=3.84),
    ]
    e = ZephyrEngine(Settings(max_soc=95))
    e.enable_twin()
    for t in range(0, 30):
        e.p1_reported(float(t), 0.0)
        result = e.step(float(t), views)
        for c in result.commands:
            assert c.kind in ("soc_limits",) or c.key == "2", c
            assert not (c.key == "2" and c.kind == "standby"), c
    view = e.distributor_view(30.0)
    assert view is not None and view["takeover"]["sets"] == ["2"] and view["active"] == ["2"]


# --- OPDRACHT-max-vermogen-en-netgrens A: one meaning, a total over the sets --------------------


def _charging_set(key: str, max_charge: int | None) -> SetView:
    data = load_fixture("charge_2400")
    data["properties"]["electricLevel"] = 50
    for pack in data["packData"]:
        pack["socLevel"] = 50
    if max_charge is not None:
        data["properties"]["chargeMaxLimit"] = max_charge
    return SetView(key, int(key), parse_report(data), True, capacity_kwh=2.4)


def test_total_maximum_limits_fast_charging() -> None:
    e = ZephyrEngine(Settings(max_charge_power=1500), Mode.FAST_CHARGE)
    assert e.step(0, [_charging_set("1", None)]).setpoint == 1500
    e = ZephyrEngine(Settings(), Mode.FAST_CHARGE)
    assert e.step(0, [_charging_set("1", None)]).setpoint == 2400  # automatic: what the set reports


def test_a_total_above_the_set_keeps_the_set_maximum() -> None:
    e = ZephyrEngine(Settings(max_charge_power=5000), Mode.FAST_CHARGE)
    assert e.step(0, [_charging_set("1", 800)]).setpoint == 800


def test_total_maximum_is_shared_over_the_sets() -> None:
    """Shadow mode with three 800 W sets and a total of 1 500 W: together 1 500 W, none above 800 W."""
    e = ZephyrEngine(Settings(max_charge_power=1500), Mode.FAST_CHARGE)
    e.enable_twin()
    views = [_charging_set(k, 800) for k in ("1", "2", "3")]
    result = None
    for t in range(0, 40, 2):
        result = e.step(float(t), views)
    assert result is not None and result.setpoint == 1500
    assert sum(result.targets.values()) == 1500
    assert all(0 <= w <= 800 for w in result.targets.values())


def test_mode_options_order() -> None:
    """Standby, Dynamic Forecasting, fast charge, fast discharge, zero meter (02-12)."""
    from zephyr_core.engine import mode_options

    assert [str(m) for m in mode_options(True)] == ["standby", "dynamic_forecasting", "fast_charge", "fast_discharge", "zero_meter"]
    assert [str(m) for m in mode_options(False)] == ["standby", "fast_charge", "fast_discharge", "zero_meter"]


def test_offgrid_socket_on_with_a_load_keeps_the_set_out_of_standby() -> None:
    """OPDRACHT-offgrid-stopcontact §7: no standby while the socket is on (gridOffMode ≠ 2) and feeds > 5 W."""
    from dataclasses import replace

    def kinds(mode: int, power: float) -> list[str]:
        e = ZephyrEngine(Settings(), mode=Mode.STANDBY)
        rep = replace(parse_report(load_fixture("deliver_760")), grid_off_mode=mode, offgrid_power=power)
        return [c.kind for c in e.step(10, [SetView("a", 1, rep, True)]).commands]

    assert "standby" not in kinds(0, 30.0)
    assert "standby" in kinds(2, 30.0)  # the socket is off: standby as usual
    assert "standby" in kinds(0, 3.0)  # on, but nothing worth mentioning on it


def test_a_4000_mix_charges_up_to_its_own_maximum() -> None:
    """OPDRACHT-mix-4000-vermogen-en-meldingen §1: the set's report and its model, not a fixed
    2400 W; an unknown model without a report: 2400 W."""
    from zephyr_core.device_table import set_max_power

    data = load_fixture("charge_2400")
    data["properties"]["electricLevel"] = 50
    for pack in data["packData"]:
        pack["socLevel"] = 50
    data["product"] = "solarFlow4000MixPro"
    data["properties"]["chargeMaxLimit"] = 4000
    data["properties"]["inverseMaxPower"] = 4000
    mix = SetView("1", 1, parse_report(data), True, capacity_kwh=8.0)
    assert ZephyrEngine(Settings(), Mode.FAST_CHARGE).step(0, [mix]).setpoint == 4000
    assert set_max_power("solarFlow4000MixPro", 4000, "deliver") == 4000
    assert set_max_power("solarFlow4000MixPro", 3000, "charge") == 3000  # the set reports less
    assert set_max_power("solarFlow2400Pro", 4000, "charge") == 2400  # the model caps it
    assert set_max_power("unknownModel", None, "charge") == 2400
    assert set_max_power("unknownModel", 1200, "charge") == 1200


@pytest.mark.parametrize(
    ("plan", "soc", "action"),
    [("H", 10, "empty"), ("N", 10, "empty"), ("H", 60, "hold"), ("L", 95, "full"), ("H", 95, "full"), ("H", 9, "charge")],
)
def test_the_status_says_empty_or_full_instead_of_hold(plan: str, soc: int, action: str) -> None:
    """OPDRACHT-status-leeg-in-plaats-van-vasthouden: 0 W with every set at its minimum is *empty*,
    also under plan H (reason plan_hold); at its maximum *full*; charging up to the minimum stays *charge*."""
    from zephyr_core.planner import Action as PlanAction

    e = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.FORECAST)
    result = None
    for t in range(0, 40, 2):
        e.p1_reported(float(t), 300 if plan != "L" else -300)
        result = e.step(float(t), [_at_soc(soc)], plan_action=PlanAction(plan))
    assert result is not None and result.action.value == action


def _passing(offgrid_w: float, socket: int = 0, soc: int = 60) -> SetView:
    """OPDRACHT-offgrid-stopcontact-set-doet-niet-mee: a set reporting ``pass`` without solar
    (``socket``: ``gridOffMode``, 0 on, 2 off)."""
    from dataclasses import replace

    from sim.device import SimSet

    rep = replace(SimSet(soc=soc).report(0), bypass=True, solar_power=0.0, offgrid_power=offgrid_w, grid_off_mode=socket)
    return SetView("0", 1, rep, True)


def test_a_long_bypass_without_solar_gets_one_command_then_rests() -> None:
    """§3.3: after 5 min of bypass while ZEPHYR wants power, the command once; then 15 min not."""
    eng = ZephyrEngine(Settings(), Mode.ZERO_METER)
    eng.set_live(True, 0.0, [])
    written: list[int] = []
    reasons = set()
    for t in range(0, 1500):
        eng.p1_reported(float(t), 300.0)
        r = eng.step(float(t), [_passing(0.0, socket=2)])  # socket off: a bypass ZEPHYR does not know
        reasons.add(r.reason.code)
        if r.commands:
            written.append(t)
    assert len(written) >= 1 and 300 <= written[0] <= 310
    # The nudge writes in one step; the next comes only after the pause.
    assert [t for t in written if t > written[0] + 5 and t < written[0] + 900] == []
    assert any(t >= written[0] + 900 for t in written)
    assert ReasonCode.NO_SET in reasons
    view = eng.bypass_view("0")
    assert view is not None and view["now"] and view["s_24h"]["other"] > 1000
    assert eng.bypass_nudges and eng.bypass_nudges[0]["kind"] == "other"


def test_a_bypass_with_solar_is_left_alone_and_says_so() -> None:
    from dataclasses import replace

    eng = ZephyrEngine(Settings(), Mode.ZERO_METER)
    eng.set_live(True, 0.0, [])
    view = _passing(0.0)
    view = SetView("0", 1, replace(view.report, solar_power=400.0), True)  # type: ignore[arg-type]
    for t in range(1000):
        eng.p1_reported(float(t), 300.0)
        r = eng.step(float(t), [view])
        assert r.commands == ()
    assert r.reason.code is ReasonCode.PASSING_SOLAR


def test_passing_to_the_off_grid_socket_is_steered_at_once() -> None:
    """§3.2, diagnostics 14-12: ``pass`` 3, socket on, 11 W, no solar, SOC 9 under a minimum of 10.
    ZEPHYR recharges at once (before: nothing written, the set stayed empty and kept passing)."""
    from dataclasses import replace

    eng = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.ZERO_METER)
    eng.set_live(True, 0.0, [])
    view = _passing(11.0, socket=0, soc=9)
    view = SetView("0", 1, replace(view.report, min_soc=10, max_soc=95), True)  # type: ignore[arg-type]
    written = []
    for t in range(60):  # well within the 5 min of the nudge (§3.3)
        eng.p1_reported(float(t), 300.0)
        r = eng.step(float(t), [view])
        assert r.reason.code is ReasonCode.RECHARGE_MIN and r.setpoint > 0
        written.extend(r.commands)
    assert written and eng.bypass_nudges == []


def _empty_with_solar(solar: float) -> SetView:
    """OPDRACHT-leeg-zon-direct-naar-huis: an 800 Plus at its minimum with its own panels."""
    from dataclasses import replace

    from sim.device import SimSet

    rep = replace(SimSet(soc=10).report(0), soc=10.0, min_soc=10, max_soc=95, solar_power=solar)
    return SetView("0", 1, rep, True)


def _run_empty(solar: float, grid: float, steps: int = 120) -> StepResult:
    eng = ZephyrEngine(Settings(min_soc=10, max_soc=95, min_power=100), Mode.ZERO_METER)
    eng.set_live(True, 0.0, [])
    r = None
    for t in range(steps):
        eng.p1_reported(float(t), grid)
        r = eng.step(float(t), [_empty_with_solar(solar)])
    assert r is not None
    return r


def test_an_empty_set_delivers_its_own_solar() -> None:
    """Empty, 180 W of solar, the house takes 400 W: the solar goes to the house (0.95 × 180), not
    into the battery and out again; nothing from the packs."""
    r = _run_empty(180.0, 400.0)
    assert r.reason.code is ReasonCode.EMPTY_SOLAR
    assert -180 < r.setpoint <= -160


def test_too_little_solar_on_an_empty_set_stays_zero() -> None:
    r = _run_empty(60.0, 400.0)
    assert r.setpoint == 0 and r.reason.code is ReasonCode.EMPTY


def test_an_empty_set_never_delivers_more_than_its_solar() -> None:
    """Even with a large demand the empty set gives only its own solar."""
    r = _run_empty(300.0, 2000.0)
    assert r.reason.code is ReasonCode.EMPTY_SOLAR and -290 <= r.setpoint < 0


def test_recharging_holds_on_around_the_minimum() -> None:
    """OPDRACHT-schaduw-bijladen-leeg-klapperen: a SOC at the minimum (the shadow twin's fraction:
    9.99 ↔ 10.00) keeps recharging until 3 % above it (past the *empty* release, 2 %), without
    flipping to *empty* each report (OPDRACHT-bijladen-tot-minimum-pendelt)."""
    import dataclasses

    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    view = _at_soc(9)
    codes = []
    for t, soc in enumerate([9.99, 10.0, 9.99, 10.0, 10.4, 10.9, 9.99, 10.0, 11.5, 12.9]):
        e.p1_reported(t * 4, 300)
        assert view.report is not None
        codes.append(e.step(t * 4, [dataclasses.replace(view, report=dataclasses.replace(view.report, soc=soc))]).reason.code)
    assert set(codes) == {ReasonCode.RECHARGE_MIN}  # one action all along
    e.p1_reported(40, 300)
    assert view.report is not None
    at_thirteen = e.step(40, [dataclasses.replace(view, report=dataclasses.replace(view.report, soc=13.0))])
    assert at_thirteen.reason.code is not ReasonCode.RECHARGE_MIN
    e.p1_reported(44, 300)
    back = e.step(44, [dataclasses.replace(view, report=dataclasses.replace(view.report, soc=10.5))])
    assert back.reason.code is not ReasonCode.RECHARGE_MIN  # above the minimum again: no new recharge


def _soc_step(e: ZephyrEngine, view: SetView, t: float, soc: float) -> ReasonCode:
    import dataclasses

    e.p1_reported(t, 300)
    assert view.report is not None
    return e.step(t, [dataclasses.replace(view, report=dataclasses.replace(view.report, soc=soc))]).reason.code


def test_a_recharge_is_not_started_again_soon_unless_deep_below() -> None:
    """OPDRACHT-bijladen-tot-minimum-pendelt §3.2: after a recharge no new one for 30 min, unless
    the SOC is 2 % below the minimum; the starts are counted for the diagnostics."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    view = _at_soc(9)
    assert _soc_step(e, view, 0, 9.9) is ReasonCode.RECHARGE_MIN
    assert _soc_step(e, view, 600, 13.0) is not ReasonCode.RECHARGE_MIN
    assert _soc_step(e, view, 1200, 9.9) is not ReasonCode.RECHARGE_MIN  # within 30 min
    assert _soc_step(e, view, 1300, 7.9) is ReasonCode.RECHARGE_MIN  # deep below: at once
    assert _soc_step(e, view, 1900, 13.0) is not ReasonCode.RECHARGE_MIN
    assert _soc_step(e, view, 1900 + 1801, 9.9) is ReasonCode.RECHARGE_MIN  # pause over
    seen = e.bypass_view("a")
    assert seen is not None and seen["recharge_min_starts_24h"] == 3


def _soc_setpoint(e: ZephyrEngine, view: SetView, t: float, soc: float, grid: float) -> tuple[ReasonCode, int]:
    import dataclasses

    e.p1_reported(t, grid)
    assert view.report is not None
    r = e.step(t, [dataclasses.replace(view, report=dataclasses.replace(view.report, soc=soc))])
    return r.reason.code, r.setpoint


def test_a_recharge_is_held_for_the_own_use_not_delivered_to_the_house() -> None:
    """A battery at its minimum recharged to a few % above it at night, and right after the house
    took that again (*Delivering 230 W*): bought from the grid and used at once, and the next
    round starts sooner. What a recharge put in stays for the sets' own use at rest until the
    battery gains energy otherwise (a planned charge, the sun)."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    view = _at_soc(9)
    assert _soc_setpoint(e, view, 0, 9.9, 800)[0] is ReasonCode.RECHARGE_MIN
    code, setpoint = _soc_setpoint(e, view, 600, 13.0, 800)  # the round is done; the house uses 800 W
    assert code is not ReasonCode.RECHARGE_MIN and setpoint >= 0
    code, setpoint = _soc_setpoint(e, view, 900, 12.6, 800)
    assert setpoint >= 0  # still held, slowly used by the sets at rest
    _soc_setpoint(e, view, 1200, 15.5, 800)  # charged since (plan or sun)
    code, setpoint = _soc_setpoint(e, view, 1210, 15.5, 800)
    assert code is ReasonCode.DELIVERING and setpoint < 0  # free again: delivers to the house


def test_a_day_at_rest_recharges_only_a_few_times() -> None:
    """§3.6: 2.9 kWh, minimum 10 %, 35 W own use at rest, recharging 300 W, no demand. Before
    (to 1 % above, released at 2 %) ± 90 starts a day; now one per ± 2.5 h at most."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    view = _at_soc(9)
    soc, starts, charging = 9.9, 0, False
    for t in range(0, 86400, 10):
        code = _soc_step(e, view, t, soc)
        now_charging = code is ReasonCode.RECHARGE_MIN
        starts += now_charging and not charging
        charging = now_charging
        soc += (300 * 0.9 if charging else -35) * 10 / 3600 / 2900 * 100
    assert starts <= 12


def test_a_full_battery_passing_a_little_solar_is_solar_to_the_house() -> None:
    """OPDRACHT-quooker-1w-en-pass2-geen-set §3.4: ``pass`` 2 at 100 % with 22 W of solar was "no
    set"; a full battery passes any solar straight to the house."""
    import dataclasses

    from zephyr_core.engine import bypass_kind

    r = _at_soc(100).report
    assert r is not None
    full = dataclasses.replace(r, soc=100.0, max_soc=100.0, solar_power=22.0, bypass=True)
    assert bypass_kind(full) == "solar"
    assert bypass_kind(dataclasses.replace(full, solar_power=0.0)) == "other"
    assert bypass_kind(dataclasses.replace(full, soc=60.0, soc_limit_charge_stopped=False)) == "other"
    assert bypass_kind(dataclasses.replace(full, stale_power=True)) == "other"


def _rest_day(hint: Callable[[float], Any]) -> int:
    """A day at rest (2.9 kWh, minimum 10 %, 35 W own use, recharging 300 W, no demand) under H;
    ``hint(t)`` gives the plan's recharge hint per moment. Returns the recharge starts."""
    import dataclasses

    from zephyr_core.engine import Mode

    e = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.FORECAST)
    view = _at_soc(9)
    soc, starts, charging = 9.9, 0, False
    for t in range(0, 86400, 10):
        e.p1_reported(t, 300)
        assert view.report is not None
        sv = dataclasses.replace(view, report=dataclasses.replace(view.report, soc=soc))
        code = e.step(t, [sv], plan_action=PlanAction.HOLD, recharge_hint=hint(t)).reason.code
        now_charging = code is ReasonCode.RECHARGE_MIN
        starts += now_charging and not charging
        charging = now_charging
        soc += (300 * 0.9 if charging else -35) * 10 / 3600 / 2900 * 100
    return starts


def test_a_recharge_coupled_to_the_plan_goes_on_until_the_next_gain() -> None:
    """OPDRACHT-bijladen-tot-minimum-pendelt §5.2/§5.3: with no gain in the plan a round goes to
    10 % above the minimum: ≤ 4 rounds a day at rest (≤ 12 without the plan)."""
    from zephyr_core.engine import RechargeHint

    assert _rest_day(lambda t: RechargeHint(10.0)) <= 4
    assert _rest_day(lambda t: None) <= 12


def test_no_separate_recharge_when_the_plan_gains_energy_soon() -> None:
    from zephyr_core.engine import Mode, RechargeHint

    e = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.FORECAST)
    view = _at_soc(9)

    def at(t: float, soc: float, hint: RechargeHint) -> ReasonCode:
        import dataclasses

        e.p1_reported(t, 300)
        assert view.report is not None
        sv = dataclasses.replace(view, report=dataclasses.replace(view.report, soc=soc))
        return e.step(t, [sv], plan_action=PlanAction.HOLD, recharge_hint=hint).reason.code

    soon = RechargeHint(3.0, wait=True)
    assert at(0, 9.5, soon) is not ReasonCode.RECHARGE_MIN
    assert at(10, 7.9, soon) is ReasonCode.RECHARGE_MIN  # deep below: still at once
    seen = e.bypass_view("a")
    assert seen is not None and seen["recharge_target"] == 3.0 and seen["recharge_wait"] is True


def test_the_recharge_hint_from_the_plan() -> None:
    from datetime import UTC, datetime, timedelta

    from zephyr_core.recharge_plan import recharge_hint

    t0 = datetime(2026, 12, 17, 0, 0, tzinfo=UTC)
    starts = [t0 + timedelta(minutes=15 * i) for i in range(48)]
    flat = [1.0 - 0.01 * i for i in range(49)]
    # no gain: the most in one round
    hint = recharge_hint(t0, starts, flat[:-1], flat[1:], 0.035, 2.9)
    assert hint is not None and hint.target == 10.0 and not hint.wait
    # a charge at 06:00: 6 h × 35 W = 0.21 kWh = 7.2 % (+1)
    after = list(flat[1:])
    after[24] = flat[24] + 1.0
    hint = recharge_hint(t0, starts, flat[:-1], after, 0.035, 2.9)
    assert hint is not None and hint.target == pytest.approx(8.2, abs=0.1) and not hint.wait
    # half an hour before it: wait
    hint = recharge_hint(t0 + timedelta(hours=5, minutes=30), starts, flat[:-1], after, 0.035, 2.9)
    assert hint is not None and hint.wait and hint.target == 3.0
    assert recharge_hint(t0 + timedelta(hours=13), starts, flat[:-1], after, 0.035, 2.9) is None


def test_the_recharge_hint_names_the_cheaper_quarters_before_the_gain() -> None:
    """IDEE-ondergrens A: with prices the hint lists the quarters before the next gain that are at
    least a cent cheaper than now; with a fixed price none."""
    from datetime import UTC, datetime, timedelta

    from zephyr_core.recharge_plan import recharge_hint

    t0 = datetime(2026, 12, 17, 0, 0, tzinfo=UTC)
    starts = [t0 + timedelta(minutes=15 * i) for i in range(16)]
    flat = [1.0 - 0.01 * i for i in range(17)]
    buy = [0.35] * 4 + [0.30] * 4 + [0.345] * 8
    hint = recharge_hint(t0, starts, flat[:-1], flat[1:], 0.029, 2.9, buy)
    assert hint is not None and hint.cheaper_in == (1.0, 1.25, 1.5, 1.75) and hint.drain_pct_h == pytest.approx(1.0)
    after = list(flat[1:])
    after[6] = flat[6] + 1.0  # a gain at 01:30: the cheaper quarters after it do not count
    hint = recharge_hint(t0, starts, flat[:-1], after, 0.029, 2.9, buy)
    assert hint is not None and hint.cheaper_in == (1.0, 1.25)
    hint = recharge_hint(t0, starts, flat[:-1], flat[1:], 0.029, 2.9, [0.30] * 16)
    assert hint is not None and hint.cheaper_in == ()
    assert recharge_hint(t0, starts, flat[:-1], flat[1:], 0.029, 2.9).cheaper_in == ()  # type: ignore[union-attr]


def test_a_recharge_below_the_minimum_waits_for_a_cheaper_quarter_it_can_reach() -> None:
    """IDEE-ondergrens A: below the minimum, a quarter 2 h ahead is cheaper. With 0.4 %/h own use
    the battery reaches it long before it is 2 points below: wait. With 1.5 %/h it would not: now.
    Deep below, or nothing cheaper: at once, as before."""
    import dataclasses

    from zephyr_core.engine import Mode, RechargeHint

    def code(soc: float, hint: RechargeHint) -> ReasonCode:
        e = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.FORECAST)
        view = _at_soc(9)
        e.p1_reported(0, 300)
        assert view.report is not None
        sv = dataclasses.replace(view, report=dataclasses.replace(view.report, soc=soc))
        return e.step(0, [sv], plan_action=PlanAction.HOLD, recharge_hint=hint).reason.code

    later = RechargeHint(10.0, cheaper_in=(2.0, 2.25), drain_pct_h=0.4)
    assert code(9.8, later) is not ReasonCode.RECHARGE_MIN
    assert code(9.8, dataclasses.replace(later, drain_pct_h=1.5)) is ReasonCode.RECHARGE_MIN
    assert code(7.9, later) is ReasonCode.RECHARGE_MIN
    assert code(9.8, RechargeHint(10.0, drain_pct_h=0.4)) is ReasonCode.RECHARGE_MIN
    assert code(9.8, dataclasses.replace(later, drain_pct_h=0.0)) is not ReasonCode.RECHARGE_MIN  # standby use unknown: wait
    assert code(7.9, dataclasses.replace(later, drain_pct_h=0.0)) is ReasonCode.RECHARGE_MIN


def test_each_recharge_below_the_minimum_is_logged_with_why() -> None:
    """26-12: the diagnostics show each recharge below the minimum: a wait once (why), the start
    (why it did not wait) and the stop, with the SOC."""
    import dataclasses

    from zephyr_core.engine import Mode, RechargeHint

    e = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.FORECAST)
    view = _at_soc(9)
    e.p1_reported(0, 300)
    assert view.report is not None
    later = RechargeHint(3.0, cheaper_in=(2.0,), drain_pct_h=0.4)

    def at(t: float, soc: float, hint: RechargeHint) -> None:
        sv = dataclasses.replace(view, report=dataclasses.replace(view.report, soc=soc))  # type: ignore[arg-type]
        e.step(t, [sv], plan_action=PlanAction.HOLD, recharge_hint=hint)

    at(0, 9.8, later)
    at(10, 9.7, later)  # still waiting: logged once
    at(20, 7.9, later)  # deep below: starts
    at(30, 13.5, later)  # target reached: stops
    log = [(x["event"], x["why"], x["soc"]) for x in e.recharge_log]
    assert log == [("wait", "cheaper_later", 9.8), ("start", "deep", 7.9), ("stop", None, 13.5)]
    assert e.recharge_log[0]["cheaper_in_h"] == [2.0] and e.recharge_log[0]["drain_pct_h"] == 0.4


def test_without_a_gain_the_recharge_goes_to_the_cheapest_quarter_not_the_most() -> None:
    """26-12: no gain in the plan (solar exported, no charge before the end) and a dear quarter now:
    recharge only what the standby use takes until the cheapest quarter ahead, not 10 points at
    once. Now the cheapest, or no prices: the most in one round."""
    from datetime import UTC, datetime, timedelta

    from zephyr_core.recharge_plan import recharge_hint

    t0 = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    starts = [t0 + timedelta(minutes=15 * i) for i in range(60)]
    flat = [0.3 - 0.001 * i for i in range(61)]
    buy = [0.28] * 4 + [0.25] * 40 + [0.15] * 4 + [0.20] * 12  # cheapest at 20:00 (11 h ahead)
    hint = recharge_hint(t0, starts, flat[:-1], flat[1:], 0.01, 2.9, buy)
    assert hint is not None and hint.target == pytest.approx(0.01 * 11 / 2.9 * 100 + 1.0, abs=0.1)
    assert hint.target < 10.0
    assert recharge_hint(t0, starts, flat[:-1], flat[1:], 0.029, 2.9, [0.10] + [0.25] * 59).target == 10.0  # type: ignore[union-attr]
    assert recharge_hint(t0, starts, flat[:-1], flat[1:], 0.029, 2.9).target == 10.0  # type: ignore[union-attr]


def test_the_shadow_twin_is_empty_at_the_sets_own_minimum() -> None:
    """REVIEW-audit-consistentie A5: in shadow mode a set with its own, higher minimum is empty at
    that minimum, the same as live (not only at the general one)."""
    import dataclasses

    from zephyr_core.twin import TwinSet

    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    e.enable_twin()
    view = dataclasses.replace(_view(), own_min_soc=30.0)
    e._twin_views(0.0, [view])
    twin = e._twins["a"] if e._twins else None
    assert isinstance(twin, TwinSet)
    twin.capacity_kwh, twin.energy_kwh = 2.0, 2.0 * 0.29  # 29 %
    assert e.twin_empty_now()
    twin.energy_kwh = 2.0 * 0.35
    assert not e.twin_empty_now()


def test_one_definition_of_not_from_the_battery() -> None:
    """REVIEW-audit-consistentie 3.5: an air conditioner and a charge point are kept off the battery
    when nothing is chosen, the rest is not; stored lists and registrations follow the same rule."""
    from zephyr_core.aircos import aircos_from_options, default_not_from_battery

    assert default_not_from_battery("airco") and default_not_from_battery("ev")
    assert not any(default_not_from_battery(k) for k in ("heat_pump", "quooker", "other", "boiler_electric"))
    items = [{"id": f"x{n}", "name": k, "kind": k, "energy_entity": f"sensor.x{n}"} for n, k in enumerate(("airco", "ev", "heat_pump"))]
    found = {
        a.kind: a.not_from_battery
        for a in aircos_from_options(
            {"excluded_aircos": items},
            energy_key="excluded_energy_entity",
            climate_key="excluded_climate_entity",
            list_key="excluded_aircos",
        )
    }
    assert found["ev"] is True and found["heat_pump"] is False


def test_the_empty_reason_gives_the_socs_of_all_sets() -> None:
    """26-12: with three sets "Battery empty (10 %)" showed the first set while the total was 15 %.
    One set: its SOC; several: the range."""
    import dataclasses

    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    e.p1_reported(0, 300)
    one = _at_soc(10)
    reason = e.step(0, [one]).reason
    assert reason.code is ReasonCode.EMPTY and reason.params["soc"] == "10"
    other = dataclasses.replace(_at_soc(10), key="b", number=2)
    third = dataclasses.replace(_at_soc(15), key="c", number=3)
    e._group = [one, other, third]
    assert e._empty_soc(one) == "10–15"
    e._group = [one, other]
    assert e._empty_soc(one) == "10"


def test_a_recharge_that_ends_at_a_full_set_does_not_hold_it_empty() -> None:
    """2-1-2027: one report of 0 % (the set restarting), then 100 % again. The recharge stopped at
    100 % and held the set "empty" for a day: the panel said *Leeg* and it delivered nothing. The hold
    is at most the target, so a full set is not empty."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    view = _at_soc(50)
    assert _soc_step(e, view, 0, 0.0) is ReasonCode.RECHARGE_MIN
    _soc_step(e, view, 4, 100.0)
    assert e._sets["a"].empty is False
    _soc_step(e, view, 8, 99.0)
    assert e._sets["a"].empty is False


def test_a_recharge_that_ends_at_its_target_still_holds() -> None:
    """The hold for the own use at rest stays for a normal recharge (13 % with a minimum of 10 %)."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    view = _at_soc(9)
    assert _soc_step(e, view, 0, 9.9) is ReasonCode.RECHARGE_MIN
    _soc_step(e, view, 600, 13.0)
    assert e._sets["a"].empty is True
