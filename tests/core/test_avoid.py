"""OPDRACHT-zephyr-api-avoid: expensive moments to avoid, judged with the plan."""

from __future__ import annotations

import itertools
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from zephyr_core.avoid import QUARTER, AvoidBlock, AvoidRequest, place_avoid, shift_of
from zephyr_core.forecast_plan import AvoidCache, BatteryInput, HorizonSlot, plan_avoid
from zephyr_core.planner import PlannerSettings

T0 = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
STARTS = [T0 + i * QUARTER for i in range(48)]  # 12:00–24:00 UTC


def _buy(q: datetime) -> float:
    return 0.60 if 16 <= q.hour < 21 else 0.20  # five expensive hours


def _cost(delta: Mapping[datetime, float]) -> float:
    return sum(kwh * _buy(q) for q, kwh in delta.items())


def test_the_blocks_keep_to_the_limits() -> None:
    req = AvoidRequest("airco", 1000.0, max_block_min=60, max_day_min=120, min_gap_min=30, min_saving_eur=0.05)
    found = place_avoid(STARTS, {q: _buy(q) for q in STARTS}, req, T0, _cost, UTC)
    assert found.blocks
    assert all(b.end - b.start <= timedelta(minutes=60) for b in found.blocks)
    assert sum((b.end - b.start for b in found.blocks), timedelta()) <= timedelta(minutes=120)
    for a, b in itertools.pairwise(found.blocks):
        assert b.start - a.end >= timedelta(minutes=30)
    # Only where it pays: in the expensive hours, with the energy back in a cheap quarter.
    assert all(16 <= b.start.hour < 21 for b in found.blocks)
    assert all(b.saving_eur >= 0.05 for b in found.blocks)
    assert found.saving_eur == pytest.approx(sum(b.saving_eur for b in found.blocks))


def test_no_block_where_it_saves_too_little() -> None:
    req = AvoidRequest("airco", 1000.0, min_saving_eur=5.0)
    assert place_avoid(STARTS, {q: _buy(q) for q in STARTS}, req, T0, _cost, UTC).blocks == []


def test_a_running_block_stays() -> None:
    req = AvoidRequest("airco", 1000.0)
    running = AvoidBlock(T0 - QUARTER, T0 + QUARTER)
    found = place_avoid(STARTS, {q: _buy(q) for q in STARTS}, req, T0, _cost, UTC, locked=[running])
    assert (running.start, running.end) in found.key()


def test_the_shift_gives_the_energy_back_after_the_block() -> None:
    delta = shift_of([(T0, T0 + 2 * QUARTER)], 0.25)
    assert delta == {T0: -0.25, T0 + QUARTER: -0.25, T0 + 2 * QUARTER: 0.25, T0 + 3 * QUARTER: 0.25}
    assert sum(delta.values()) == pytest.approx(0.0)


def _slots() -> list[HorizonSlot]:
    # Expensive in the evening, cheap after it; no solar; the airco is in the house use.
    return [HorizonSlot(q, _buy(q) - 0.15, _buy(q), _buy(q) - 0.1, 0.4, 0.0, False) for q in STARTS]


def test_a_full_battery_that_delivers_anyway_gives_no_block() -> None:
    full = BatteryInput(capacity_kwh=11.04, soc=95.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    req = AvoidRequest("airco", 1000.0, min_saving_eur=0.05)
    _slots_after, plans = plan_avoid(_slots(), full, T0, PlannerSettings(), [req], UTC)
    assert plans["airco"].blocks == []


def test_without_battery_help_the_expensive_quarters_are_avoided_and_lower_saves_less() -> None:
    empty = BatteryInput(capacity_kwh=11.04, soc=10.0, min_soc=10.0, max_soc=95.0, charge_kw=0.01, deliver_kw=0.01)
    off = AvoidRequest("airco", 1000.0, min_saving_eur=0.05)
    shifted, plans = plan_avoid(_slots(), empty, T0, PlannerSettings(), [off], UTC)
    blocks = plans["airco"].blocks
    assert blocks and all(16 <= b.start.hour < 21 for b in blocks)
    # The plan counts with less use in the block and more after it.
    first = blocks[0]
    by_start = {s.start: s for s in shifted}
    assert by_start[first.start].load_kwh == pytest.approx(0.15)  # 0.4 − 0.25
    assert by_start[first.end].load_kwh > 0.4
    lower = AvoidRequest("airco", 1000.0, min_saving_eur=0.05, action="lower", lower_c=2.0)
    _shifted, lowered = plan_avoid(_slots(), empty, T0, PlannerSettings(), [lower], UTC)
    assert 0 < (lowered["airco"].saving_eur or 0.0) < (plans["airco"].saving_eur or 0.0)


def test_the_request_survives_a_round_trip() -> None:
    req = AvoidRequest("airco", 1200.0, action="lower", lower_c=1.5, earliest=T0, deadline=T0 + timedelta(days=1))
    assert AvoidRequest.from_dict(req.as_dict()) == req


def test_the_blocks_are_judged_again_only_for_a_new_hour_or_other_prices() -> None:
    empty = BatteryInput(capacity_kwh=11.04, soc=10.0, min_soc=10.0, max_soc=95.0, charge_kw=0.01, deliver_kw=0.01)
    req = AvoidRequest("airco", 1000.0)
    cache = AvoidCache()
    first_slots, first = cache.plan(_slots(), empty, T0, PlannerSettings(), [req], UTC)
    # Later in the hour, another SOC: the same blocks on the horizon, not judged again.
    again_slots, again = cache.plan(_slots(), replace(empty, soc=30.0), T0 + timedelta(minutes=40), PlannerSettings(), [req], UTC)
    assert cache.judged == 1 and cache.reused == 1
    assert again["airco"].key() == first["airco"].key() and again_slots == first_slots
    cache.plan(_slots(), empty, T0 + timedelta(hours=1), PlannerSettings(), [req], UTC)  # a new hour
    cheaper = [replace(s, buy=0.1) if s.start == T0 + 30 * QUARTER else s for s in _slots()]
    cache.plan(cheaper, empty, T0 + timedelta(hours=1, minutes=5), PlannerSettings(), [req], UTC)  # another price
    assert cache.judged == 3
