"""Flexible loads (SPEC-zephyr-control Z2): an amount of energy before a deadline."""

from __future__ import annotations

import dataclasses
import itertools
from datetime import UTC, datetime, timedelta

import pytest

from zephyr_core.flexible import FlexRequest, place_all, place_flexible, with_flexible
from zephyr_core.forecast_plan import QUARTER, HorizonSlot, excluded_import_kwh
from zephyr_core.planner import GridLimit

NOW = datetime(2026, 12, 8, 18, 0, tzinfo=UTC)


def _slots(prices: list[float], load_kw: float = 0.4, solar_kw: float = 0.0) -> list[HorizonSlot]:
    return [HorizonSlot(NOW + i * QUARTER, p, p, p * 0.5, load_kw / 4, solar_kw / 4, False) for i, p in enumerate(prices)]


def _req(kwh: float, hours: float = 12, **kw: object) -> FlexRequest:
    return FlexRequest("ev", kwh, NOW + timedelta(hours=hours), **{"max_w": 7400.0, "min_w": 1380.0, **kw})  # type: ignore[arg-type]


def test_the_cheapest_quarters_before_the_deadline() -> None:
    # Evening expensive, night cheap from quarter 24 (00:00) for 2 hours.
    prices = [0.40] * 24 + [0.10] * 8 + [0.30] * 16
    plan = place_flexible(_slots(prices), _req(7.4), (), NOW)
    assert plan.reachable and plan.kwh == pytest.approx(7.4)
    assert min(plan.quarters) >= NOW + 24 * QUARTER and max(plan.quarters) < NOW + 32 * QUARTER
    assert plan.cost == pytest.approx(0.74)
    blocks = plan.blocks()
    assert len(blocks) == 1 and blocks[0]["power_w"] == 7400


def test_the_deadline_and_not_reachable() -> None:
    prices = [0.20] * 48
    plan = place_flexible(_slots(prices), _req(30.0, hours=2), (), NOW)
    assert not plan.reachable and plan.kwh == pytest.approx(7.4 * 2)
    assert max(plan.quarters) < NOW + timedelta(hours=2)


def test_the_grid_limit_leaves_room_for_the_house() -> None:
    # 25 A on one phase (5.75 kW at 100 %), house 3 kW: 2.75 kW for the car, in 230 V steps of 6 A.
    limits = (GridLimit(5.75),)
    plan = place_flexible(_slots([0.2] * 16, load_kw=3.0), _req(2.0, min_w=1380, step_w=230), limits, NOW)
    assert all(kwh / 0.25 <= 2.75 + 1e-9 for kwh in plan.quarters.values())
    assert plan.blocks()[0]["power_w"] in (2760 - 230, 2530)
    # No room for the minimum: nothing.
    none = place_flexible(_slots([0.2] * 16, load_kw=5.0), _req(2.0), limits, NOW)
    assert none.kwh == 0 and not none.reachable


def test_solar_left_over_is_cheap_and_solar_only_uses_only_that() -> None:
    prices = [0.25] * 16
    slots = _slots(prices, load_kw=0.5, solar_kw=3.0)  # 2.5 kW left over
    plan = place_flexible(slots, _req(1.0, hours=4, source="solar_only", min_w=0), (), NOW)
    assert all(kwh / 0.25 <= 2.5 + 1e-9 for kwh in plan.quarters.values())
    assert plan.cost == pytest.approx(1.0 * 0.125)  # at the export price it does not earn


def test_not_interruptible_takes_one_window() -> None:
    prices = [0.1, 0.5, 0.1, 0.1, 0.1, 0.5, 0.1] + [0.3] * 9
    plan = place_flexible(_slots(prices), _req(3 * 1.85, hours=4, interruptible=False), (), NOW)
    starts = sorted(plan.quarters)
    assert starts == [NOW + i * QUARTER for i in (2, 3, 4)]


def test_min_block_keeps_runs_together() -> None:
    prices = [0.1, 0.5] * 8 + [0.2] * 16
    plan = place_flexible(_slots(prices), _req(3.7, hours=8, min_block_min=30), (), NOW)
    starts = sorted(plan.quarters)
    runs = 1 + sum(1 for a, b in itertools.pairwise(starts) if b - a != QUARTER)
    assert all(len(b) for b in plan.blocks()) and runs <= 1  # one run of ≥ 2 quarters, not single cheap quarters


def test_in_the_horizon_as_a_load_the_battery_does_not_feed() -> None:
    slots = _slots([0.1] * 8)
    plan = place_flexible(slots, _req(1.85, hours=2), (), NOW)
    out = with_flexible(slots, plan)
    first = min(plan.quarters)
    slot = next(s for s in out if s.start == first)
    assert slot.excluded_kwh == pytest.approx(plan.quarters[first]) and slot.load_kwh == pytest.approx(0.1)
    assert excluded_import_kwh(slot) == pytest.approx(plan.quarters[first])


def test_two_loads_share_the_grid_room() -> None:
    limits = (GridLimit(9.2),)  # 40 A one phase
    _out, plans = place_all(
        _slots([0.1] * 4 + [0.4] * 12, load_kw=0.0),
        [_req(7.4, hours=4), FlexRequest("boiler", 2.0, NOW + timedelta(hours=4), 2000.0)],
        limits,
        NOW,
    )
    for start in plans["ev"].quarters.keys() & plans["boiler"].quarters.keys():
        assert (plans["ev"].quarters[start] + plans["boiler"].quarters[start]) / 0.25 <= 9.2 + 1e-9
    assert plans["ev"].reachable and plans["boiler"].reachable


def test_a_run_that_has_started_goes_on() -> None:
    """§4.2.4: a new plan does not move a run that is going for a small gain."""
    prices = [0.20] * 8 + [0.19] * 8 + [0.30] * 16  # a little cheaper later
    first = place_flexible(_slots([0.20] * 8 + [0.25] * 24), _req(3.7, hours=8), (), NOW)
    assert min(first.quarters) == NOW
    later = NOW + QUARTER  # a quarter into the run, the prices moved a little
    slots = _slots(prices)
    fresh = place_flexible(slots, _req(3.7, hours=8), (), later)
    held = place_flexible(slots, _req(3.7, hours=8), (), later, previous=first)
    assert min(fresh.quarters) > later  # alone it would start again later
    assert later in held.quarters and held.reachable  # but the run goes on
    # A big gain moves it after all.
    cheap = _slots([0.20] * 8 + [0.01] * 8 + [0.30] * 16)
    moved = place_flexible(cheap, _req(3.7, hours=8), (), later, previous=first)
    assert later not in moved.quarters and moved.cost < held.cost


def test_a_run_that_may_not_pause_always_goes_on() -> None:
    first = place_flexible(_slots([0.2] * 32), _req(3.7, hours=8, interruptible=False), (), NOW)
    later = NOW + QUARTER
    cheap = _slots([0.2] * 8 + [0.01] * 24)
    held = place_flexible(cheap, _req(3.7, hours=8, interruptible=False), (), later, previous=first)
    assert later in held.quarters and sorted(held.quarters) == sorted(q for q in first.quarters if q >= later)


def _fixed(start_q: int, end_q: int, watts: float = 3700.0, **kw: object) -> FlexRequest:
    blocks = ((NOW + start_q * QUARTER, NOW + end_q * QUARTER, watts),)
    return FlexRequest("ev", 0.0, NOW + end_q * QUARTER, watts, fixed_blocks=blocks, origin="evcc", **kw)  # type: ignore[arg-type]


def test_fixed_blocks_stay_where_the_other_planner_put_them() -> None:
    """IDEE-evcc-plan-in-zephyr Z8: EVCC's 01:00–04:00 at 3.7 kW, although 22:00 is cheaper: not moved,
    in the horizon as a load the batteries do not feed."""
    prices = [0.40] * 16 + [0.10] * 8 + [0.30] * 24
    slots = _slots(prices)
    out, plans = place_all(slots, [_fixed(28, 40)], (), NOW)
    plan = plans["ev"]
    assert plan.fixed and plan.origin == "evcc"
    assert set(plan.quarters) == {NOW + i * QUARTER for i in range(28, 40)}
    assert plan.kwh == pytest.approx(3.7 * 3) and plan.reachable
    assert plan.cost == pytest.approx(3.7 * 3 * 0.30)
    assert out[30].excluded_kwh == pytest.approx(slots[30].excluded_kwh + 3.7 / 4)
    assert plan.as_dict()["fixed"] is True


def test_fixed_blocks_count_from_now_and_come_before_flexible_loads() -> None:
    """A block that has begun counts from now; a flexible load sees the room the fixed one leaves."""
    prices = [0.10] * 48
    late = NOW + 7 * QUARTER + timedelta(minutes=5)  # 10 minutes into quarter 7 is left
    _, plans = place_all(
        _slots(prices),
        [_fixed(4, 8, 7400.0)],
        [GridLimit(kw=8.0)],
        late,
    )
    assert plans["ev"].quarters == {NOW + 7 * QUARTER: pytest.approx(7.4 * 10 / 60)}
    boiler = place_all(
        _slots(prices), [FlexRequest("boiler", 1.0, NOW + timedelta(hours=3), 3000.0), _fixed(0, 4, 7400.0)], [GridLimit(kw=8.0)], NOW
    )[1]
    # Next to the car only the 0.2 kW the 8 kW limit leaves (house 0.4 kW + car 7.4 kW).
    assert all(boiler["boiler"].quarters.get(NOW + i * QUARTER, 0.0) <= 0.05 + 1e-6 for i in range(4))


def test_fixed_blocks_over_the_grid_limit_are_a_conflict() -> None:
    """Z9: EVCC's 7.4 kW next to a house of 0.4 kW under an 8 kW limit: fine; under 6 kW: 1.8 kW over,
    consecutive quarters as one stretch."""
    from zephyr_core.flexible import grid_conflicts

    slots = _slots([0.2] * 16)
    plans = place_all(slots, [_fixed(4, 8, 7400.0)], [GridLimit(kw=8.0)], NOW)[1]
    assert plans["ev"].conflicts == []
    plans = place_all(slots, [_fixed(4, 8, 7400.0)], [GridLimit(kw=6.0)], NOW)[1]
    assert plans["ev"].conflicts == [
        {"start": (NOW + 4 * QUARTER).isoformat(), "end": (NOW + 8 * QUARTER).isoformat(), "kind": "grid_limit", "over_w": 1800}
    ]
    assert plans["ev"].as_dict()["conflicts"] == plans["ev"].conflicts
    assert grid_conflicts({NOW: 1.85}, slots, ()) == []  # no limit known


def test_battery_rules_in_fixed_blocks() -> None:
    """Z8b: hold, no_charge and limit on the quarters of the blocks; the strictest wins."""
    from zephyr_core.flexible import active_charge_cap_w, with_battery_rules

    slots = _slots([0.2] * 8)
    hold = _fixed(2, 4, battery="hold")
    out = with_battery_rules(slots, [hold])
    assert [s.battery_rule for s in out] == [None, None, "hold", "hold", None, None, None, None]
    assert out[2].rule_charge_cap_kw == 0.0 and out[2].planner_slot().grid_charge_cap_kwh == 0.0
    limit = _fixed(3, 6, battery="limit", battery_max_charge_w=800.0)
    out = with_battery_rules(slots, [hold, limit])
    assert [s.battery_rule for s in out][2:6] == ["hold", "hold", "limit", "limit"]
    assert out[4].planner_slot().grid_charge_cap_kwh == pytest.approx(0.2)
    assert with_battery_rules(slots, [_fixed(2, 4)]) == slots  # free: nothing
    assert active_charge_cap_w([limit], NOW + 3 * QUARTER) == ("limit", 800.0)
    assert active_charge_cap_w([hold, limit], NOW + 3 * QUARTER) == ("hold", 0.0)
    assert active_charge_cap_w([limit], NOW) is None
    back = FlexRequest.from_dict(limit.as_dict())
    assert back.battery == "limit" and back.battery_max_charge_w == 800.0


def test_the_planner_holds_in_a_hold_block_and_charges_before_it() -> None:
    """Z8b: cheap night, hold 02:00–04:00 → no L or N in the block, the battery fills around it."""
    from zephyr_core.planner import Action, Battery, PlannerSettings, Slot, plan

    bat = Battery(capacity_kwh=4.0, charge_kw=2.4, deliver_kw=2.4)
    night = [Slot(0.25, 0.10, 0.05, 0.3, 0.0, battery_rule="hold" if 8 <= i < 16 else None) for i in range(24)]
    evening = [Slot(0.25, 0.45, 0.05, 0.6, 0.0) for _ in range(8)]
    result = plan(night + evening, bat, 0.0, PlannerSettings(steps=40))
    assert all(a in (Action.HOLD, Action.HOLD_EXPORT) for a in result.actions[8:16])
    assert any(a is Action.CHARGE for a in result.actions[:8] + result.actions[16:24])
    limited = [Slot(0.25, 0.10, 0.05, 0.0, 0.0, battery_rule="limit", grid_charge_cap_kwh=0.2)] * 4
    capped = plan(limited + evening, bat, 0.0, PlannerSettings(steps=40))
    assert all(st.grid_charged <= 0.2 + 1e-9 for st in capped.steps[:4])


def test_feedback_on_a_fixed_plan_names_a_cheaper_one() -> None:
    """Z9: EVCC charges 01:00–04:00 at € 0.30 while 22:00–24:00 is € 0.10: ZEPHYR's choice for the
    same 11.1 kWh before 04:00, and the saving. With ``earliest`` after the cheap hours: none."""
    prices = [0.40] * 16 + [0.10] * 8 + [0.30] * 24
    plan = place_all(_slots(prices), [_fixed(28, 40)], (), NOW)[1]["ev"]
    assert plan.best is not None and plan.best.kwh == pytest.approx(3.7 * 3)
    assert plan.best.cost < plan.cost and plan.saving == pytest.approx(plan.cost - plan.best.cost)
    feedback = plan.feedback()
    assert feedback["saving"] == round(plan.saving, 2) and feedback["best"]["blocks"][0]["start"] == (NOW + 16 * QUARTER).isoformat()
    assert plan.as_dict()["best"] == feedback["best"]
    late = _fixed(28, 40, earliest=NOW + 24 * QUARTER)
    plan = place_all(_slots(prices), [late], (), NOW)[1]["ev"]
    assert plan.saving == pytest.approx(0.0) and plan.feedback()["best"] is None


def test_a_single_reservation_is_compared_with_a_single_block() -> None:
    """A reservation of 5.75 h (one block) got "cheaper: 22:45–05:15", 6.5 h with gaps: the cheapest
    quarters, not a block the charger can do. One block is compared with one block of the same length."""
    prices = [0.40] * 8 + [0.20, 0.20, 0.35, 0.35, 0.20, 0.20, 0.35, 0.20] + [0.25] * 20 + [0.40] * 12
    plan = place_all(_slots(prices), [_fixed(12, 35, watts=10600.0)], (), NOW)[1]["ev"]
    assert plan.best is not None
    blocks = plan.best.blocks()
    assert len(blocks) == 1
    start, end = (datetime.fromisoformat(blocks[0][k]) for k in ("start", "end"))
    assert end - start == 23 * QUARTER  # 5.75 h, as the reservation
    assert plan.best.kwh == pytest.approx(plan.kwh)


def test_feedback_counts_the_sun_and_hides_a_small_saving() -> None:
    """Z9: the solar left over is counted at the export price; a saving under € 0.10 is not shown."""
    prices = [0.30] * 48
    sunny = _slots(prices[:8], solar_kw=4.4) + _slots(prices[8:])[:40]
    sunny = [HorizonSlot(NOW + i * QUARTER, s.market, s.buy, s.sell, s.load_kwh, s.solar_kwh, False) for i, s in enumerate(sunny)]
    plan = place_all(sunny, [_fixed(8, 20)], (), NOW)[1]["ev"]
    assert plan.solar_kwh == pytest.approx(0.0)
    assert plan.best is not None and plan.best.solar_kwh > 1.0 and plan.feedback()["best"] is not None
    flat = place_all(_slots([0.30] * 16 + [0.29] * 32), [_fixed(4, 8)], (), NOW)[1]["ev"]
    assert 0.0 <= flat.saving < 0.10 and flat.feedback()["best"] is None


# --- Z8e: release the blocks when the load is done ------------------------------------------------


def _blocked(**kw: object) -> FlexRequest:
    start = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)
    blocks = ((start, start + timedelta(hours=4), 11000.0),)
    return FlexRequest(
        load="ev",
        energy_kwh=44,
        deadline=blocks[0][1],
        max_w=11000,
        fixed_blocks=blocks,
        battery="limit",
        battery_max_charge_w=800,
        **kw,  # type: ignore[arg-type]
    )


def _run(watch: object, req: FlexRequest, readings: list[tuple[int, float | None]]) -> list[tuple[int, str]]:
    """(minute after 01:00, W) every 30 s up to the next reading; the steps that came out."""
    from zephyr_core.flexible import ReleaseWatch

    assert isinstance(watch, ReleaseWatch)
    start = req.fixed_blocks[0][0]
    out = []
    for (minute, w), (nxt, _) in itertools.pairwise([*readings, (readings[-1][0] + 1, None)]):
        t = minute * 60
        while t < nxt * 60:
            now = start + timedelta(seconds=t)
            step = watch.step(req, w, now)
            if step == "release":
                req = FlexRequest(**{**{f: getattr(req, f) for f in req.__dataclass_fields__}, "released_at": watch.below_since})
                out.append((t // 60, step))
            elif step == "restore":
                req = FlexRequest(**{**{f: getattr(req, f) for f in req.__dataclass_fields__}, "released_at": None})
                out.append((t // 60, step))
            t += 30
    return out


def test_a_load_done_releases_its_blocks() -> None:
    from zephyr_core.flexible import ReleaseWatch

    req = _blocked()
    steps = _run(ReleaseWatch(), req, [(0, 11000.0), (210, 3.0), (240, 3.0)])  # done at 04:30
    assert steps == [(220, "release")]  # 10 min below 50 W


def test_not_released_before_it_drew_and_not_without_a_meter() -> None:
    from zephyr_core.flexible import ReleaseWatch

    req = _blocked()
    assert _run(ReleaseWatch(), req, [(0, 0.0), (60, 11000.0), (100, 0.0), (130, 0.0)]) == [(110, "release")]
    assert _run(ReleaseWatch(), req, [(0, 0.0), (239, 0.0)]) == []  # never drew
    assert _run(ReleaseWatch(), req, [(0, 11000.0), (30, None), (239, None)]) == []  # no reading


def test_drawing_again_brings_the_rule_back_once() -> None:
    from zephyr_core.flexible import ReleaseWatch

    req = _blocked()
    steps = _run(ReleaseWatch(), req, [(0, 11000.0), (60, 0.0), (80, 2000.0), (90, 0.0), (110, 2000.0), (120, 0.0), (140, 0.0)])
    assert steps == [(70, "release"), (82, "restore"), (100, "release")]  # no second restore


def test_effective_cuts_the_blocks_at_the_release() -> None:
    req = _blocked()
    start = req.fixed_blocks[0][0]
    done = FlexRequest(**{**{f: getattr(req, f) for f in req.__dataclass_fields__}, "released_at": start + timedelta(hours=3, minutes=30)})
    assert done.effective().fixed_blocks == ((start, start + timedelta(hours=3, minutes=30), 11000.0),)
    assert FlexRequest.from_dict(done.as_dict()).released_at == done.released_at
    early = FlexRequest(**{**{f: getattr(req, f) for f in req.__dataclass_fields__}, "released_at": start - timedelta(minutes=1)})
    assert early.effective().fixed_blocks == ()


def test_the_plan_says_what_fixed_blocks_changed_and_shows_them() -> None:
    """OPDRACHT-externe-laadblokken-zichtbaar-in-plan: EVCC charges 20:00–22:00 with ``hold`` in the
    cheap evening; the battery would have charged there and now charges in the next cheap stretch.
    The notes say so (``hold_for_flex``, ``moved_for_flex``), the view lists the block per quarter."""
    from zephyr_core.flexible import fixed_per_quarter, fixed_view, with_battery_rules, without_fixed
    from zephyr_core.forecast_plan import BatteryInput, make_plan
    from zephyr_core.plan_why import flex_notes
    from zephyr_core.planner import PlannerSettings

    prices = [0.30] * 8 + [0.10] * 8 + [0.30] * 8 + [0.12] * 8 + [0.45] * 16  # 18:00 … 06:00
    bat = BatteryInput(capacity_kwh=5.0, soc=10.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    ev = _fixed(8, 16, battery="hold")
    slots, plans = place_all(_slots(prices), [ev], (), NOW)
    slots = with_battery_rules(slots, [ev])
    settings = PlannerSettings()
    with_ev = make_plan(slots, bat, NOW, settings)
    without = make_plan(without_fixed(slots, plans), bat, NOW, settings)
    assert any(st.grid_charged > 0.01 for st in without.plan.steps[8:16])  # it would charge in the block
    notes = flex_notes(slots, with_ev.plan.steps, without.plan.steps, plans, {})
    codes = [n["code"] for n in notes]
    assert codes == ["hold_for_flex", "moved_for_flex"]
    hold, moved = notes
    assert hold["name"] == "evcc" and hold["planned_by"] == "evcc" and hold["rule"] == "hold"
    assert hold["from"] == (NOW + 8 * QUARTER).isoformat() and hold["to"] == (NOW + 16 * QUARTER).isoformat()
    assert (NOW + 8 * QUARTER).isoformat() <= moved["from"] < (NOW + 16 * QUARTER).isoformat() and moved["kwh"] > 0
    assert moved["to"] is not None and moved["to"] >= (NOW + 16 * QUARTER).isoformat()
    # A consumer's name wins over who planned it.
    assert flex_notes(slots, with_ev.plan.steps, None, plans, {"ev": "Laadpaal"})[0]["name"] == "Laadpaal"

    view = fixed_view(plans, {})
    # Who planned it is known (EVCC): not unknown; neither a consumer nor an origin: unknown.
    assert view[0]["unknown"] is False
    stale = {"control_ev": dataclasses.replace(plans["ev"], origin=None)}
    assert fixed_view(stale, {})[0]["unknown"] is True
    assert fixed_view(stale, {"control_ev": "EV Lader"})[0]["unknown"] is False
    assert len(view) == 1 and view[0]["kw"] == 3.7 and view[0]["kwh"] == pytest.approx(7.4) and view[0]["battery"] == "hold"
    assert view[0]["start"] == (NOW + 8 * QUARTER).isoformat() and view[0]["end"] == (NOW + 16 * QUARTER).isoformat()
    assert view[0]["cost"] == pytest.approx(plans["ev"].cost, abs=0.01)
    assert fixed_per_quarter(plans)[NOW + 8 * QUARTER] == [{"key": "ev", "kw": 3.7}]


def test_a_load_zephyr_places_itself_is_shown_apart_from_the_fixed_blocks() -> None:
    """OPDRACHT-ui-eigen-geplande-verbruikers: a water heater on kWh per day is placed by ZEPHYR, not
    by another planner. It is not a fixed block, so it went missing from the view; it now has a list
    and per-quarter loads of its own, and the fixed blocks stay as they were."""
    from zephyr_core.flexible import fixed_per_quarter, fixed_view

    prices = [0.30] * 8 + [0.10] * 8 + [0.30] * 32
    boiler = FlexRequest("boiler", 2.0, NOW + timedelta(hours=12), 2000.0, min_w=2000.0, consumer="boiler")
    _, plans = place_all(_slots(prices), [_fixed(20, 24), boiler], (), NOW)
    own = fixed_view(plans, {"boiler": "Boiler"}, fixed=False)
    assert [(v["key"], v["name"], v["kw"]) for v in own] == [("boiler", "Boiler", 2.0)]
    assert own[0]["kwh"] == pytest.approx(2.0) and own[0]["start"] >= (NOW + 8 * QUARTER).isoformat()
    assert own[0]["end"] <= (NOW + 16 * QUARTER).isoformat()
    assert [v["key"] for v in fixed_view(plans, {})] == ["ev"]
    per_quarter = fixed_per_quarter(plans, fixed=False)
    assert sum(len(v) for v in per_quarter.values()) == 4 and all(v == [{"key": "boiler", "kw": 2.0}] for v in per_quarter.values())
    assert all(item["key"] == "ev" for v in fixed_per_quarter(plans).values() for item in v)


def _charger(kwh: float, **kw: object) -> FlexRequest:
    return _req(kwh, hours=8, **{"max_w": 10350.0, "min_w": 4140.0, **kw})


@pytest.mark.parametrize("minutes", [0, 5, 10])
def test_planning_halfway_a_quarter_keeps_the_power_of_that_quarter(minutes: int) -> None:
    """A plan made in the middle of a quarter gives that quarter the same power as at its start, not
    the rest of its kWh spread over a whole quarter (10 350 W, 6 900 W, 3 450 W under the minimum)."""
    slots = _slots([0.10] * 4 + [0.40] * 28)  # the first hour is the cheapest
    now = NOW + timedelta(minutes=minutes)
    plan = place_flexible(slots, _charger(20.0), (), now)
    assert plan.blocks()[0]["power_w"] == 10350
    assert plan.power_at(now) == pytest.approx(10350)
    assert plan.quarters[NOW] == pytest.approx(10.35 * (15 - minutes) / 60)  # the energy: only the rest of the quarter


def test_planning_again_in_a_running_run_keeps_its_power() -> None:
    """Each new plan halfway through a quarter of a running run (plug in, a new goal, a replan)
    keeps the power; before, it went down with every plan."""
    slots = _slots([0.10] * 4 + [0.40] * 28)
    plan = place_flexible(slots, _charger(20.0), (), NOW)
    for minutes in (5, 10, 14):
        now = NOW + timedelta(minutes=minutes)
        plan = place_flexible(slots, _charger(20.0 - 10.35 * minutes / 60), (), now, previous=plan)
        assert plan.power_at(now) == pytest.approx(10350)
        assert plan.blocks()[0]["power_w"] == 10350


def test_less_energy_lowers_the_power_but_not_the_rest_of_the_quarter() -> None:
    """With less energy still needed the last run is lower, also in the quarter of now, and no
    lower than the energy asks for."""
    slots = _slots([0.10] + [0.40] * 31)  # only the quarter of now is cheap
    now = NOW + timedelta(minutes=10)
    # 5 minutes at 6 kW: 0.5 kWh.
    plan = place_flexible(slots, _charger(0.5, min_block_min=0), (), now)
    assert plan.reachable and plan.kwh == pytest.approx(0.5)
    assert plan.power_at(now) == pytest.approx(6000)
    assert [b["power_w"] for b in plan.blocks()] == [6000]


def test_a_fixed_block_halfway_a_quarter_keeps_its_power() -> None:
    from zephyr_core.flexible import place_fixed

    req = _fixed(0, 8, watts=7400.0)
    now = NOW + timedelta(minutes=10)
    plan = place_fixed(_slots([0.2] * 32), req, now)
    assert plan.power_at(now) == pytest.approx(7400)
    assert plan.blocks() == [{"start": NOW.isoformat(), "end": (NOW + 8 * QUARTER).isoformat(), "power_w": 7400}]


def test_the_fixed_view_carries_the_battery_limit() -> None:
    """A reservation with a charge limit for the battery shows that limit, not "does not charge"."""
    from zephyr_core.flexible import fixed_view, place_fixed

    req = _fixed(0, 8, battery="limit", battery_max_charge_w_per_set=800.0)
    view = fixed_view({"ev": place_fixed(_slots([0.2] * 32), req, NOW)}, {})
    assert view[0]["battery"] == "limit" and view[0]["battery_max_charge_w_per_set"] == 800.0
    assert view[0]["battery_max_charge_w"] is None
