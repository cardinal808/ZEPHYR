"""OPDRACHT-zephyr-api-plan-snelheid: the coarse search finds (nearly) the best start, with far
fewer full plans than judging every start."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

import zephyr_core.appliances as core_appliances
from zephyr_core.appliances import QUARTER, PlannedRun, default_profile
from zephyr_core.forecast_plan import BatteryInput, HorizonSlot, plan_appliances
from zephyr_core.planner import PlannerSettings

T0 = datetime(2026, 12, 19, 0, 0, tzinfo=UTC)


def _slots(shape: str) -> list[HorizonSlot]:
    out = []
    for i in range(192):
        hour = (i // 4) % 24
        if shape == "wave":
            buy = 0.28 + 0.08 * math.sin(i / 7.0) + 0.03 * math.cos(i / 2.3)
        elif shape == "evening":
            buy = 0.40 if 16 <= hour < 21 else 0.24
        else:  # solar at noon, cheap night
            buy = 0.22 if hour < 6 else 0.33
        solar = max(0.0, 0.5 * math.sin((hour - 8) / 8 * math.pi)) if shape == "solar" and 8 <= hour < 16 else 0.0
        out.append(HorizonSlot(T0 + i * QUARTER, buy - 0.12, buy, buy - 0.1, 0.12, solar, False))
    return out


def _runs() -> list[PlannedRun]:
    return [
        PlannedRun("dryer", T0, T0 + timedelta(hours=24)),
        PlannedRun("washer", T0, T0 + timedelta(hours=15)),
        PlannedRun("washer", T0, T0 + timedelta(hours=15)),
    ]


PROFILES = {"dryer": default_profile("dryer"), "washer": default_profile("washer")}


@pytest.mark.parametrize("shape", ["wave", "evening", "solar"])
@pytest.mark.parametrize("soc", [15.0, 60.0])
def test_the_coarse_search_is_as_good_and_much_cheaper(shape: str, soc: float, monkeypatch: pytest.MonkeyPatch) -> None:
    bat = BatteryInput(capacity_kwh=11.0, soc=soc, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    fast_runs, fast = _runs(), {}
    plan_appliances(_slots(shape), bat, T0, PlannerSettings(), fast_runs, PROFILES, stats=fast)
    monkeypatch.setattr(core_appliances, "FULL_SEARCH", 10_000)  # judge every start: the old way
    full_runs, full = _runs(), {}
    plan_appliances(_slots(shape), bat, T0, PlannerSettings(), full_runs, PROFILES, stats=full)
    fast_cost = sum(r.details["cost"] for r in fast_runs)
    full_cost = sum(r.details["cost"] for r in full_runs)
    assert fast_cost <= full_cost + 0.05  # within a few cents of the best
    assert fast["plans"] <= full["plans"] / 3


def test_a_replan_keeps_the_starts_until_prices_or_the_wish_change() -> None:
    """§3: a new quarter with the same known prices and wish judges nothing again; new prices do."""
    from dataclasses import replace

    from zephyr_core.forecast_plan import ApplianceCache

    cache = ApplianceCache()
    bat = BatteryInput(capacity_kwh=11.0, soc=50.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    slots = _slots("evening")
    runs = _runs()
    cache.plan(slots, bat, T0, PlannerSettings(), runs, PROFILES)
    starts = [r.best_start for r in runs]
    assert cache.misses == 1 and cache.reused == 0 and cache.last["plans"] > 0

    later = T0 + QUARTER  # a new quarter, the forecast moved a little, the SOC 2 % lower
    moved = [replace(s, load_kwh=s.load_kwh + 0.01) for s in slots[1:]]
    again = _runs()
    cache.plan(moved, replace(bat, soc=48.0), later, PlannerSettings(), again, PROFILES)
    assert cache.reused == 1 and [r.best_start for r in again] == starts

    pricier = [replace(s, buy=s.buy + 0.05) if i == 60 else s for i, s in enumerate(moved)]
    cache.plan(pricier, replace(bat, soc=48.0), later, PlannerSettings(), _runs(), PROFILES)
    assert cache.reused == 1 and cache.misses == 3  # a changed price: judged again


def test_a_long_horizon_is_judged_only_up_to_after_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """31-12: on a HA Green with a horizon of 317 quarters a dishwasher took 23 full plans of 3 s.
    Now fewer plans, each only up to 12 hours after the window, and the start as good."""
    import zephyr_core.forecast_plan as forecast_plan

    slots = []
    for i in range(317):
        buy = 0.28 + 0.08 * math.sin(i / 7.0) + 0.03 * math.cos(i / 2.3)
        slots.append(HorizonSlot(T0 + i * QUARTER, buy - 0.12, buy, buy - 0.1, 0.12, 0.0, i >= 192))
    bat = BatteryInput(capacity_kwh=11.0, soc=40.0, min_soc=10.0, max_soc=95.0, charge_kw=2.4, deliver_kw=2.4)
    lengths: list[int] = []
    real = forecast_plan.plan

    def spy(horizon: Any, *args: Any, **kwargs: Any) -> Any:
        lengths.append(len(horizon))
        return real(horizon, *args, **kwargs)

    monkeypatch.setattr(forecast_plan, "plan", spy)
    runs, stats = [PlannedRun("dishwasher", T0, T0 + timedelta(hours=24))], {}
    plan_appliances(slots, bat, T0, PlannerSettings(), runs, {"dishwasher": default_profile("dishwasher")}, stats=stats)
    assert stats["plans"] <= 16
    assert max(lengths) == 36 * 4  # the window (24 h) and 12 h after it, not 317 quarters
    assert runs[0].best_start is not None
