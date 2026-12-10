"""Z8d (IDEE-evcc-plan-in-zephyr): large consumers on the sets' breaker get priority."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from conftest import load_fixture
from zephyr_core.aircos import AircoConfig, shared_breaker_w
from zephyr_core.engine import Mode, SetView, ZephyrEngine, charge_groups, fuse_groups, shared_on
from zephyr_core.flexible import FlexRequest, place_all, with_breaker
from zephyr_core.forecast_plan import QUARTER, HorizonSlot
from zephyr_core.planner import Action, Battery, Slot, step
from zephyr_core.settings import Settings
from zephyr_core.zensdk import parse_report

NOW = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)
EV = AircoConfig("airco_2", "Laadpaal", "sensor.ev_energy", power_entity="sensor.ev_power", kind="ev", sets_breaker="all")


def _set(key: str, phase: str | None) -> SetView:
    data = load_fixture("charge_2400")
    data["properties"]["electricLevel"] = 50
    data["properties"]["chargeMaxLimit"] = 2400
    for pack in data["packData"]:
        pack["socLevel"] = 50
    return SetView(key, int(key), parse_report(data), True, capacity_kwh=2.4, phase=phase)


def test_a_three_phase_consumer_counts_a_third_per_phase_and_amps_on_each() -> None:
    assert shared_breaker_w(EV, 11040, "power") == pytest.approx({"L1": 3680, "L2": 3680, "L3": 3680})
    assert shared_breaker_w(EV, 16, "current") == pytest.approx({"L1": 3680, "L2": 3680, "L3": 3680})
    one = AircoConfig("airco_3", "Boiler", "sensor.b", power_entity="sensor.bp", kind="other", sets_breaker="L2")
    assert shared_breaker_w(one, 2000, "power") == {"L2": 2000}
    off = AircoConfig("airco_4", "Other", "sensor.o", power_entity="sensor.op", kind="other")
    assert shared_breaker_w(off, 2000, "power") == {}
    assert shared_on({"L2": 2000}, ["L1"]) == 0
    assert shared_on({"L2": 2000}, [None]) == 2000  # an unknown phase: the worst


def test_charging_room_per_circuit_is_the_fuse_less_the_consumer() -> None:
    """3 × 20 A, margin 90 %: 4,140 W per phase; the car at 11 kW leaves 460 W, at 6 kW 2,140 W."""
    views = [_set("1", "L1"), _set("2", "L1")]
    groups = fuse_groups(views, 20.0, 90.0)
    assert [g.cap_w for g in groups] == pytest.approx([4140])
    assert [g.cap_w for g in charge_groups(groups, views, shared_breaker_w(EV, 11040, "power"))] == pytest.approx([460])
    assert [g.cap_w for g in charge_groups(groups, views, shared_breaker_w(EV, 6000, "power"))] == pytest.approx([2140])
    # A 16 A default circuit is no breaker the user named: unchanged.
    default = fuse_groups(views, None, 90.0)
    assert [g.cap_w for g in charge_groups(default, views, shared_breaker_w(EV, 11040, "power"))] == [default[0].cap_w]


@pytest.mark.parametrize(("ev_w", "most"), [(11040, 460), (6000, 2140), (0, 2400)])
def test_one_set_charges_only_what_the_breaker_leaves(ev_w: float, most: float) -> None:
    e = ZephyrEngine(Settings(group_fuse=20.0, fuse_margin=90), Mode.FAST_CHARGE)
    e.enable_twin()
    e.shared_breaker_w = shared_breaker_w(EV, ev_w, "power")
    result = None
    for t in range(0, 60, 2):
        result = e.step(float(t), [_set("1", "L1")])
    assert result is not None and most - 50 <= result.setpoint <= most + 1


def test_two_sets_share_what_the_breaker_leaves() -> None:
    e = ZephyrEngine(Settings(group_fuse=20.0, fuse_margin=90), Mode.FAST_CHARGE)
    e.enable_twin()
    e.shared_breaker_w = shared_breaker_w(EV, 6000, "power")
    views = [_set("1", "L1"), _set("2", "L1")]
    result = None
    for t in range(0, 60, 2):
        result = e.step(float(t), views)
    assert result is not None and 2140 - 50 <= result.setpoint <= 2140 + 1
    view = e.fuse_view()
    assert view[0]["cap_w"] == 4140 and view[0]["charge_cap_w"] == 2140 and view[0]["shared_w"] == 2000


def test_the_planner_charges_from_the_grid_within_the_cap() -> None:
    bat = Battery(capacity_kwh=10.0, charge_kw=2.4, deliver_kw=2.4)
    free = step(Slot(0.25, 0.1, 0.05, 0.0, 0.0), bat, 0.0, Action.CHARGE)
    capped = step(Slot(0.25, 0.1, 0.05, 0.0, 0.0, grid_charge_cap_kwh=0.115), bat, 0.0, Action.CHARGE)
    assert free.grid_charged == pytest.approx(0.6)
    assert capped.grid_charged == pytest.approx(0.115)


def test_the_blocks_of_a_consumer_on_the_breaker_lower_the_cap_in_those_quarters() -> None:
    slots = [HorizonSlot(NOW + i * QUARTER, 0.2, 0.2, 0.1, 0.1, 0.0, False) for i in range(8)]
    blocks = ((NOW + 2 * QUARTER, NOW + 4 * QUARTER, 11040.0),)
    req = FlexRequest("auto", 0.0, NOW + 4 * QUARTER, 11040.0, fixed_blocks=blocks, origin="evcc", consumer="airco_2")
    out, plans = place_all(slots, [req], [], NOW)
    seen: list[dict[str, float]] = []

    def cap(shared: dict[str, float]) -> float | None:
        seen.append(shared)
        return 0.46

    out = with_breaker(out, plans, [req], {"airco_2": EV}, cap)
    assert [s.breaker_charge_cap_kw for s in out] == [None, None, 0.46, 0.46, None, None, None, None]
    assert seen == [pytest.approx({"L1": 3680, "L2": 3680, "L3": 3680})]  # the same quarters: asked once
    assert out[2].planner_slot().grid_charge_cap_kwh == pytest.approx(0.115)
    # Not on the breaker: nothing changes.
    assert with_breaker(slots, plans, [req], {}, cap) == slots
    assert NOW + timedelta(hours=1) == out[4].start
