"""OPDRACHT-status-leeg-in-plaats-van-vasthouden (decision 14-12): a hold at min_SOC that waits for
cheaper charging is titled *empty*; on the buffer it stays a hold."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from zephyr_core.plan_why import _hold_why
from zephyr_core.planner import Action


def _outcome() -> SimpleNamespace:
    t = datetime(2026, 12, 14, 18, tzinfo=UTC)
    hold = SimpleNamespace(action=Action.HOLD, price=0.30, start=t, end=t + timedelta(hours=2), solar_kwh=0.0, indicative=False)
    charge = SimpleNamespace(
        action=Action.CHARGE, price=0.20, start=t + timedelta(hours=6), end=t + timedelta(hours=8), solar_kwh=0.0, indicative=False
    )
    return SimpleNamespace(blocks=[hold, charge])


def test_a_hold_at_the_minimum_waiting_for_cheaper_is_empty() -> None:
    settings = SimpleNamespace(no_deliver_slots=0)
    at_floor = _hold_why(_outcome(), 0, 4, 11, 0.0, 0.5, 10.0, False, settings, [])
    assert at_floor["code"] == "hold_wait_cheaper" and at_floor["empty"] is True
    on_buffer = _hold_why(_outcome(), 0, 4, 11, 0.5, 0.5, 15.0, False, settings, [])
    assert on_buffer["code"] == "hold_wait_cheaper" and "empty" not in on_buffer
