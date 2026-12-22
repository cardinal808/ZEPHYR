"""Mode Dynamic Forecasting: the engine carries out the planner's action (SPEC-planner §7)."""

from __future__ import annotations

from conftest import load_fixture
from zephyr_core.engine import Action, Mode, ReasonCode, SetView, ZephyrEngine
from zephyr_core.planner import Action as Plan
from zephyr_core.settings import Settings
from zephyr_core.zensdk import parse_report


def _view(fixture: str = "deliver_760", **props: int) -> SetView:
    data = load_fixture(fixture)
    data["properties"].update(props)
    return SetView("a", 1, parse_report(data), True)


def _engine() -> ZephyrEngine:
    return ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.FORECAST)


def _step(e: ZephyrEngine, t: float, plan: Plan | None, grid: float = 300.0, view: SetView | None = None):  # type: ignore[no-untyped-def]
    e.p1_reported(t, grid)
    return e.step(t, [view or _view()], plan_action=plan)


def test_charge_at_full_power_from_the_start() -> None:
    e = _engine()
    r = _step(e, 0, Plan.CHARGE)
    assert r.reason.code is ReasonCode.PLAN_CHARGE
    assert r.setpoint == 2400
    assert r.action is Action.CHARGE
    assert "laadt 2400 W uit het net" in r.reason.text("nl")


def test_charge_keeps_going_10_s_after_the_plan_stops_then_pauses_2_minutes() -> None:
    e = _engine()
    _step(e, 0, Plan.CHARGE)
    r = _step(e, 5, Plan.DELIVER)
    assert r.reason.code is ReasonCode.PLAN_CHARGE  # within 10 s: keep charging
    r = _step(e, 11, Plan.DELIVER)
    assert r.reason.code is not ReasonCode.PLAN_CHARGE
    assert r.setpoint <= 0
    # Back to L within 2 minutes: wait, without delivering.
    r = _step(e, 60, Plan.CHARGE)
    assert r.reason.code is ReasonCode.PLAN_CHARGE_WAIT
    assert r.setpoint <= 0
    assert "pauze van 2 minuten" in r.reason.text("nl")
    r = _step(e, 11 + 121, Plan.CHARGE)
    assert r.reason.code is ReasonCode.PLAN_CHARGE


def test_full_battery_with_plan_charge_holds() -> None:
    e = _engine()
    r = _step(e, 0, Plan.CHARGE, view=_view(electricLevel=95))
    assert r.setpoint <= 0
    assert r.reason.code is not ReasonCode.PLAN_CHARGE


def test_hold_does_not_deliver() -> None:
    e = _engine()
    for t in range(0, 20, 2):
        r = _step(e, t, Plan.HOLD, grid=800)
    assert r.setpoint == 0
    assert r.reason.code is ReasonCode.PLAN_HOLD
    assert r.action is Action.HOLD


def test_hold_still_charges_from_solar_surplus() -> None:
    e = _engine()
    for t in range(0, 50, 2):  # a surplus starts after solar_start_window (30 s)
        r = _step(e, t, Plan.HOLD, grid=-1500, view=_view(packInputPower=0, outputHomePower=0, outputLimit=0, acMode=1))
    assert r.setpoint > 0
    assert r.reason.code is ReasonCode.CHARGING_SOLAR


def test_deliver_and_no_plan_are_zero_on_the_meter() -> None:
    for plan in (Plan.DELIVER, None):
        e = _engine()
        for t in range(0, 20, 2):
            r = _step(e, t, plan, grid=300)
        assert r.setpoint < 0
        assert r.reason.code is ReasonCode.DELIVERING


def test_export_at_full_power_but_not_right_after_grid_charging() -> None:
    e = _engine()
    r = _step(e, 0, Plan.EXPORT)
    assert r.reason.code is ReasonCode.PLAN_EXPORT and r.setpoint == -2400
    e = _engine()
    _step(e, 0, Plan.CHARGE)
    r = _step(e, 20, Plan.EXPORT)
    assert r.reason.code is not ReasonCode.PLAN_EXPORT  # grid charging stopped < 2 min ago
    r = _step(e, 20 + 121, Plan.EXPORT)
    assert r.reason.code is ReasonCode.PLAN_EXPORT


def test_export_stops_at_min_soc() -> None:
    e = _engine()
    r = _step(e, 0, Plan.EXPORT, view=_view(electricLevel=10))
    assert r.reason.code is not ReasonCode.PLAN_EXPORT
    assert r.setpoint >= 0


def test_x_does_not_sell_what_a_recharge_bought() -> None:
    """A battery at its minimum recharged to 2 % above it and the plan exported it in 2 minutes,
    then recharged again: a loop every ~17 minutes with 60+ switches a day. The export waits for the
    recharge to finish and for a real amount above the minimum."""
    e = _engine()
    r = _step(e, 0, Plan.EXPORT, view=_view(electricLevel=9))
    assert r.reason.code is ReasonCode.RECHARGE_MIN
    r = _step(e, 10, Plan.EXPORT, view=_view(electricLevel=12))  # no longer empty, still recharging
    assert r.reason.code is not ReasonCode.PLAN_EXPORT and r.setpoint >= 0
    r = _step(e, 20, Plan.EXPORT, view=_view(electricLevel=13))  # the recharge is done
    assert r.reason.code is not ReasonCode.PLAN_EXPORT and r.setpoint >= 0
    r = _step(e, 30, Plan.EXPORT, view=_view(electricLevel=15))
    assert r.reason.code is ReasonCode.PLAN_EXPORT
    # Once exporting, it goes on to the minimum as before.
    r = _step(e, 40, Plan.EXPORT, view=_view(electricLevel=12))
    assert r.reason.code is ReasonCode.PLAN_EXPORT


def test_plan_is_ignored_in_zero_meter_mode() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.ZERO_METER)
    r = _step(e, 0, Plan.CHARGE)
    assert r.reason.code is not ReasonCode.PLAN_CHARGE


def test_hold_after_a_charge_block_keeps_its_reason_while_the_set_stops() -> None:
    # 29-11 07:00: after L the reason flipped each second between plan_hold and idle_small
    # while the set ran down from 1 921 W to 0 W.
    e = _engine()
    for t in range(0, 40):
        _step(e, t, Plan.CHARGE, grid=2600 + t % 3, view=_view("deliver_760", gridInputPower=2390, outputHomePower=0))
    reasons = set()
    for t in range(40, 70):
        r = _step(e, t, Plan.HOLD, grid=2140 + t % 3, view=_view("deliver_760", gridInputPower=1920, outputHomePower=0))
        # A step on a report of the set in between, without a new P1 (as in HA).
        between = e.step(t + 0.5, [_view("deliver_760", gridInputPower=1920, outputHomePower=0)], plan_action=Plan.HOLD)
        if t >= 51:  # after the 10 s in which L carries on
            reasons |= {r.reason.code, between.reason.code}
            assert r.setpoint == between.setpoint == 0
    assert reasons == {ReasonCode.PLAN_HOLD}


# --- Scan #8: the planner chooses between storing solar (H) and exporting it (H0) ---------------

_IDLE = {"packInputPower": 0, "outputHomePower": 0, "outputLimit": 0, "acMode": 1}


def _hold(action: Plan, seconds: int = 50):  # type: ignore[no-untyped-def]
    e = _engine()
    r = None
    for t in range(0, seconds, 2):
        e.p1_reported(t, -800.0 - t % 4)
        r = e.step(t, [_view(**_IDLE)], plan_action=action)
    return r


def test_h0_sends_the_solar_surplus_to_the_grid() -> None:
    r = _hold(Plan.HOLD_EXPORT)
    assert r.setpoint == 0
    assert r.reason.code is ReasonCode.PLAN_HOLD_EXPORT
    assert "zonne-overschot gaat naar het net" in r.reason.text("nl")


def test_h_always_stores_the_solar_surplus() -> None:
    # The engine no longer judges the value itself under H: the plan chose to store.
    r = _hold(Plan.HOLD)
    assert r.setpoint > 0 and r.reason.code is ReasonCode.CHARGING_SOLAR


def test_h0_does_not_deliver() -> None:
    e = _engine()
    r = None
    for t in range(0, 50, 2):
        e.p1_reported(t, 600.0 + t % 4)  # import: the house needs power
        r = e.step(t, [_view(**_IDLE)], plan_action=Plan.HOLD_EXPORT)
    assert r is not None and r.setpoint == 0


def test_a_waiting_surplus_gives_its_reason() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    r = None
    for t in range(0, 120, 2):
        # 200 W: above the minimum + restart margin (150 W), below the solar start power (250 W).
        e.p1_reported(t, -200.0 - t % 4)
        r = e.step(t, [_view(**_IDLE)])
    assert r is not None and r.setpoint == 0
    assert r.reason.code is ReasonCode.CHARGING_SOLAR_SKIPPED
    assert 150 <= r.reason.params["surplus"] <= 190
    assert "zonne-overschot" in r.reason.text("nl")


# OPDRACHT-buffer-motor-levert-uit-buffer: N delivered the buffer the plan keeps.


def _held(plan: Plan, soc: int, buffer: float, grid: float = 600.0, key: str = "a"):  # type: ignore[no-untyped-def]
    e = _engine()
    view = _view(electricLevel=soc)
    r = None
    for t in range(0, 20, 2):
        e.p1_reported(t, grid)
        r = e.step(t, [view], plan_action=plan, hold_buffer=buffer)
    return e, r


def test_n_keeps_the_buffer() -> None:
    _e, r = _held(Plan.DELIVER, soc=13, buffer=10.0)  # minimum 10 + buffer 10 = 20 %
    assert r.setpoint == 0 and r.reason.code is ReasonCode.PLAN_BUFFER_HOLD
    assert "buffer" in r.reason.text("nl")


def test_n_delivers_above_the_buffer_and_when_the_quarter_may_use_it() -> None:
    _e, r = _held(Plan.DELIVER, soc=40, buffer=10.0)
    assert r.setpoint < 0 and r.reason.code is ReasonCode.DELIVERING
    _e, r = _held(Plan.DELIVER, soc=13, buffer=0.0)  # reserve_free: the runner passes 0
    assert r.setpoint < 0


def test_x_does_not_export_the_buffer() -> None:
    _e, r = _held(Plan.EXPORT, soc=15, buffer=10.0)
    assert r.reason.code is not ReasonCode.PLAN_EXPORT and r.setpoint >= 0


def test_buffer_hysteresis_one_point() -> None:
    e = _engine()
    held = []
    for t, soc in enumerate((19, 20, 20, 21, 20)):
        e.p1_reported(t * 2, 600)
        e.step(t * 2, [_view(electricLevel=soc)], plan_action=Plan.DELIVER, hold_buffer=10.0)
        held.append(e._sets["a"].buffer_held)
    assert held == [True, True, True, False, True]  # free again from 21 (floor 20 + 1)


def test_hold_and_charge_ignore_the_buffer() -> None:
    _e, r = _held(Plan.HOLD, soc=13, buffer=10.0)
    assert r.reason.code is ReasonCode.PLAN_HOLD


def test_each_set_stops_at_its_own_buffer() -> None:
    e = _engine()
    low = _view(electricLevel=15)
    high_data = load_fixture("deliver_760")
    high_data["properties"].update(electricLevel=50)
    high = SetView("b", 2, parse_report(high_data), True)
    for t in range(0, 20, 2):
        e.p1_reported(t, 600)
        e.step(t, [low, high], plan_action=Plan.DELIVER, hold_buffer=10.0)
    assert e._sets["a"].buffer_held and not e._sets["b"].buffer_held
    _charge, deliver, _why = e._limits(low, False)
    assert deliver == 0
    _charge, deliver, _why = e._limits(high, False)
    assert deliver > 0


def test_a_block_rule_overrides_a_lagging_plan() -> None:
    """Z8b live: in a hold block no delivering and no grid charging; in a limit block at most the limit."""
    e = _engine()
    e.block_rule = ("hold", 0.0)
    r = _step(e, 0, Plan.DELIVER, grid=7000.0)  # the car charges without a meter: still no delivering
    assert r.setpoint >= 0 and r.reason.code is not ReasonCode.PLAN_CHARGE
    r = _step(e, 2, Plan.CHARGE, grid=7000.0)
    assert r.setpoint <= 0 or r.reason.code is not ReasonCode.PLAN_CHARGE
    e = _engine()
    e.block_rule = ("limit", 800.0)
    r = _step(e, 0, Plan.CHARGE)
    assert r.reason.code is ReasonCode.PLAN_CHARGE and r.setpoint == 800
    e = _engine()
    e.block_rule = ("no_charge", 0.0)
    r = _step(e, 0, Plan.CHARGE)
    assert r.reason.code is not ReasonCode.PLAN_CHARGE and r.setpoint <= 0


def test_no_export_from_the_battery_while_the_solar_bonus_runs() -> None:
    """OPDRACHT-zonnebonus-geen-accu-export-in-tijdvak: X becomes N (to the house only), also when
    the plan lags; fast discharging delivers only to the house; the meter target stays on import."""
    e = _engine()
    e.no_battery_export = True
    r = _step(e, 0, Plan.EXPORT, grid=300)
    assert r.reason.code is not ReasonCode.PLAN_EXPORT and r.setpoint > -2400
    for t in range(2, 30, 2):
        r = _step(e, t, Plan.EXPORT, grid=300)
    assert r.setpoint < 0 and r.reason.code is ReasonCode.DELIVERING  # zero on the meter (a P1 that stays at 300 W)
    fast = ZephyrEngine(Settings(min_soc=10, max_soc=95, target_grid_deliver=-50.0), Mode.FAST_DISCHARGE)
    fast.no_battery_export = True
    for t in range(0, 30, 2):
        fast.p1_reported(t, 300.0)
        r = fast.step(t, [_view()])
    assert r.reason.code is ReasonCode.BONUS_NO_EXPORT and r.setpoint < 0
    # Zero on the meter: with the P1 at the target (−50 W would be export) it does not deliver more.
    fast2 = ZephyrEngine(Settings(min_soc=10, max_soc=95, target_grid_deliver=-50.0), Mode.FAST_DISCHARGE)
    fast2.no_battery_export = True
    for t in range(0, 30, 2):
        fast2.p1_reported(t, -20.0)
        r = fast2.step(t, [_view(outputHomePower=0, outputPackPower=0, packInputPower=0)])
    assert r.setpoint >= 0  # exporting 20 W: no more from the battery, though the target says −50 W
    assert "zonnebonus" in r.reason.text("nl")


def test_a_limit_per_set_holds_for_every_set() -> None:
    """OPDRACHT-suggesties S3: a total of 2400 W shares 1200 W per set; with 800 W per set no set
    goes above 800 W (before, the per-set limit became one total for the distributor to share)."""
    import dataclasses

    report = parse_report(load_fixture("deliver_760"))
    for per_set, most in ((None, 1200), (800.0, 800)):
        e = _engine()
        e.block_rule = ("limit", 2400.0)
        e.block_rule_per_set = per_set
        targets: dict[str, int] = {}
        for t in range(0, 120, 5):  # the sets report what they were given
            views = [
                SetView(k, n, dataclasses.replace(report, ac_exchange=float(targets.get(k, 0))), True) for k, n in (("a", 1), ("b", 2))
            ]
            e.p1_reported(t, 300.0)
            r = e.step(t, views, plan_action=Plan.CHARGE)
            assert r.reason.code is ReasonCode.PLAN_CHARGE
            targets = r.targets
        assert max(targets.values()) == most
    assert targets == {"a": 800, "b": 800}  # with the limit per set: each 800 W


def test_x_stopping_at_the_buffer_says_so_while_the_set_runs_down() -> None:
    """OPDRACHT-quooker-1w-en-pass2-geen-set §3.2 (diagnosis 16-12 18:15:53): X reaches the buffer
    (min 10 + 20) while the set still delivers 2068 W and the meter exports 1267 W. It said
    "demand too small (1238 W)"; it is the buffer."""
    e = _engine()
    above = _view(electricLevel=31, outputHomePower=2068, outputLimit=2070)
    for t in range(0, 20, 2):
        e.p1_reported(t, -1250.0)
        r = e.step(t, [above], plan_action=Plan.EXPORT, hold_buffer=20.0)
    assert r.reason.code is ReasonCode.PLAN_EXPORT
    at_buffer = _view(electricLevel=30, outputHomePower=2068, outputLimit=2070)
    for t in range(20, 30, 1):
        e.p1_reported(t, -1267.0 - t % 2 * 20)
        r = e.step(t, [at_buffer], plan_action=Plan.EXPORT, hold_buffer=20.0)
        assert r.reason.code is not ReasonCode.IDLE_SMALL, t
    assert r.setpoint == 0 and r.reason.code is ReasonCode.PLAN_BUFFER_HOLD


# Issue #780: under H0 a set with solar on its own DC inputs delivers a steady level of it.

_DC_SUN = {**_IDLE, "solarInputPower": 1500, "outputPackPower": 1500}


def _h0(seconds: int, props: dict[str, int], grid: float = 600.0, blocked: bool = False, start: int = 0, e: ZephyrEngine | None = None):  # type: ignore[no-untyped-def]
    e = e or _engine()
    r = None
    for t in range(start, start + seconds, 2):
        e.p1_reported(t, grid + t % 4)
        r = e.step(t, [_view(**props)], plan_action=Plan.HOLD_EXPORT, export_blocked=blocked)
    return e, r


def test_h0_delivers_the_sets_own_dc_solar_whatever_the_house_uses() -> None:
    for grid in (600.0, 2500.0, -300.0):
        _, r = _h0(400, _DC_SUN, grid)  # 30 s to start, then up 10 W/s
        assert r is not None and r.reason.code is ReasonCode.PLAN_EXPORT_SOLAR, grid
        assert r.setpoint == -1520, grid  # searches 20 W above the solar reported (#781)
        assert "1520 W van hun eigen zon" in r.reason.text("nl")


def test_h0_without_dc_solar_or_with_export_blocked_stays_at_zero() -> None:
    _, r = _h0(400, _IDLE)
    assert r is not None and r.setpoint == 0 and r.reason.code is not ReasonCode.PLAN_EXPORT_SOLAR
    _, r = _h0(400, _DC_SUN, blocked=True)
    assert r is not None and r.setpoint == 0 and r.reason.code is not ReasonCode.PLAN_EXPORT_SOLAR


def test_h0_starts_on_lasting_solar_and_rises_slowly() -> None:
    e, r = _h0(20, _DC_SUN)
    assert r is not None and r.setpoint == 0  # less than the start window: still stored
    e, r = _h0(30, _DC_SUN, start=20, e=e)
    assert r is not None and -400 <= r.setpoint < 0  # started, going up 10 W/s


def test_a_cloud_lowers_the_level_at_once_and_it_comes_back_slowly() -> None:
    e, r = _h0(400, _DC_SUN)
    assert r is not None and r.setpoint == -1520
    cloud = {**_DC_SUN, "solarInputPower": 400, "outputPackPower": 0, "packInputPower": 1100}
    e, r = _h0(10, cloud, start=400, e=e)
    assert r is not None and r.setpoint == -400  # down at once: the packs do not make up the rest
    # The sun back: the set holds its panels back to what it delivers (400 W reported).
    back = {**_DC_SUN, "solarInputPower": 400, "outputPackPower": 0}
    e, r = _h0(50, back, start=410, e=e)
    assert r is not None and r.setpoint == -400  # no searching for a minute after the packs helped
    e, r = _h0(20, back, start=470, e=e)
    assert r is not None and r.setpoint == -420  # searching again: 20 W above what it reports


def test_a_set_that_holds_its_panels_back_keeps_its_level() -> None:
    """#781 (measured on a Mix Pro): while its packs neither charge nor deliver, a set reports as solar
    what it delivers (the panels held back), and the packs make up only from some 30 W above it. A
    level of "reported solar × efficiency" then went down step by step until it stopped. It searches
    above the reported solar now and backs off when the packs help."""
    e = _engine()
    true_w = 600
    setpoint = 0
    seen: list[int] = []
    for t in range(0, 900, 2):
        out = -setpoint
        reported = true_w if out <= 0 else min(true_w, out)  # held back to what it delivers
        packs = max(out - true_w, 0)  # the packs make up above the panels' power
        props = {**_IDLE, "solarInputPower": reported, "packInputPower": packs, "outputPackPower": 0 if out else true_w}
        e.p1_reported(t, 600.0 + t % 4)
        r = e.step(t, [_view(**props)], plan_action=Plan.HOLD_EXPORT)
        setpoint = r.setpoint
        if t >= 500:
            seen.append(setpoint)
    assert seen and min(seen) <= max(seen) < 0  # still delivering at the end
    assert all(-620 <= s <= -560 for s in seen), (min(seen), max(seen))  # around the panels' 600 W


def test_leaving_h0_forgets_the_level() -> None:
    e, r = _h0(400, _DC_SUN)
    assert r is not None and r.setpoint == -1520
    e.p1_reported(400, 600.0)
    e.step(400, [_view(**_DC_SUN)], plan_action=Plan.HOLD)
    e, r = _h0(10, _DC_SUN, start=402, e=e)
    assert r is not None and r.setpoint == 0  # starts again with the rules
