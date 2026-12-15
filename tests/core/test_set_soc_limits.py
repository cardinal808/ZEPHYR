"""OPDRACHT-soc-grenzen-per-set: own minimum and maximum per set, written to the set; a set not in use."""

from __future__ import annotations

import copy
import dataclasses

from conftest import load_fixture
from zephyr_core.engine import SetView, ZephyrEngine
from zephyr_core.settings import Settings
from zephyr_core.totals import SetSnapshot, planner_limits
from zephyr_core.zensdk import parse_report


def _view(key: str = "a", soc: int = 60, **own: object) -> SetView:
    data = copy.deepcopy(load_fixture("charge_2400"))
    data["properties"]["electricLevel"] = soc
    for pack in data["packData"]:
        pack["socLevel"] = soc
    return dataclasses.replace(SetView(key, 1, parse_report(data), True), **own)


def _limits(e: ZephyrEngine, t: float, views: list[SetView]) -> dict[str, dict[str, int]]:
    e.p1_reported(t, 0)
    return {c.key: c.props for c in e.step(t, views).commands if c.kind == "soc_limits"}


def test_an_own_minimum_is_written_to_that_set_only() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    written = _limits(e, 0, [_view("a"), _view("b", own_min_soc=25.0)])
    assert "a" not in written  # it reports 10–100 % already
    assert written["b"] == {"minSoc": 250, "socSet": 1000, "smartMode": 0}


def test_an_own_maximum_stops_charging_there() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    view = _view(soc=80, own_max_soc=80.0)
    assert _limits(e, 0, [view])["a"]["socSet"] == 800
    assert e.soc_bounds(view) == (10, 80)
    e.step(1, [view])
    assert e._limits(view, False)[0] == 0.0  # full at its own maximum
    lower = _view(soc=70, own_max_soc=80.0)
    e.p1_reported(2, 0)
    e.step(2, [lower])  # 2 % below it: not full any more (hysteresis)
    assert e._limits(lower, False)[0] > 0


def test_an_own_maximum_below_the_firmware_range_is_kept_by_zephyr() -> None:
    """60 % is below what the set takes (70–100 %): 70 % is written, ZEPHYR stops at 60 itself."""
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    view = _view(soc=60, own_max_soc=60.0)
    assert _limits(e, 0, [view])["a"]["socSet"] == 700
    assert e.written_limits(view) == (10, 70) and e.own_limits(view) == (10, 60)
    assert e._limits(view, False)[0] == 0.0


def test_without_own_limits_nothing_changes() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95))
    assert _limits(e, 0, [_view()])["a"] == {"minSoc": 100, "socSet": 950, "smartMode": 0}


def test_a_set_not_in_use_gets_0_w_once_and_is_left_alone() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=100))
    on, off = _view("a"), _view("b", enabled=False)
    e.p1_reported(0, 0)
    first = [c for c in e.step(0, [on, off]).commands if c.key == "b"]
    assert [(c.kind, c.cause, c.props.get("outputLimit"), c.props.get("inputLimit")) for c in first] == [("power", "not_in_use", 0, 0)]
    for t in (10, 20, 30):
        e.p1_reported(t, 500)
        assert not [c for c in e.step(t, [on, off]).commands if c.key == "b"]
    # In use again: steered as any set, everything written afresh when needed.
    e.p1_reported(40, 0)
    e.step(40, [on, dataclasses.replace(off, enabled=True)])
    state = e._sets["b"]
    assert state.released is False and state.last_sent_at == 40  # steered again straight away


def test_the_planner_battery_with_own_limits() -> None:
    """Set 1 max 80 (10 kWh), set 2 as usual (5 kWh): usable 7 + 4.5 kWh."""
    report = parse_report(load_fixture("charge_2400"))
    one = SetSnapshot(dataclasses.replace(report, soc=50.0), 10.0, True, own_max_soc=80.0)
    two = SetSnapshot(dataclasses.replace(report, soc=90.0), 5.0, True)
    low, high, soc = planner_limits([one, two], 0.0, 10.0, 100.0)  # type: ignore[misc]
    assert low == 10.0
    assert (high - low) / 100 * 15 == 7.0 + 4.5
    assert (soc - low) / 100 * 15 == 4.0 + 4.0  # (50 − 10) % of 10 + (90 − 10) % of 5
    assert planner_limits([dataclasses.replace(one, own_max_soc=None), two], 0.0, 10.0, 100.0) is None
