"""OPDRACHT-apparaat-start-trap: the start is compared with the cheapest start, not step by step
with each start that is CHEAPER_BY cheaper (which got stuck on a step halfway down)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import pytest

import zephyr_core.appliances as core_appliances
from zephyr_core.appliances import QUARTER, PlannedRun, place_runs, quarter_energy

T0 = datetime(2026, 12, 18, 22, 45, tzinfo=UTC)
PROFILE = [1000.0] * 60  # 1 kWh in an hour


def _prices(values: list[float]) -> dict[datetime, float]:
    return {T0 + i * QUARTER: v for i, v in enumerate(values)}


def _cost(prices: Mapping[datetime, float]):
    def cost(extra: Mapping[datetime, float]) -> float:
        return sum(kwh * prices.get(q, 1.0) for q, kwh in extra.items())

    return cost


def _place(prices: dict[datetime, float], hours: int = 24, rank: bool = True) -> PlannedRun:
    run = PlannedRun("dishwasher", T0, T0 + timedelta(hours=hours))
    cost = _cost(prices)
    place_runs([run], {"dishwasher": PROFILE}, T0, cost, cost if rank else None)
    return run


def _night() -> list[float]:
    # 0.325 now, down in steps under 2 ct to 0.263 at 05:15, then up again; 24 h of quarters.
    down = [round(0.325 - 0.0025 * i, 4) for i in range(26)]  # 22:45 → 05:00
    return down + [0.263] * 4 + [round(0.263 + 0.004 * i, 4) for i in range(1, 67)]


@pytest.mark.parametrize("full", [False, True])
def test_a_falling_price_is_followed_to_the_bottom(full: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    if full:
        monkeypatch.setattr(core_appliances, "FULL_SEARCH", 10_000)
    prices = _prices(_night())
    run = _place(prices)
    assert run.best_start is not None
    chosen = sum(kwh * prices[q] for q, kwh in quarter_energy(PROFILE, run.best_start).items())
    # The cheapest hour costs ~0.263; within TIE of it, the earliest such start.
    assert chosen <= 0.2632 + core_appliances.TIE
    assert run.details["cheapest_cost"] == pytest.approx(0.2632, abs=0.001)
    assert run.details["cost"] - run.details["cheapest_cost"] <= core_appliances.TIE
    assert run.best_start <= datetime.fromisoformat(run.details["cheapest_start"])


def test_too_little_saving_starts_now() -> None:
    values = [0.334] * 4 + [0.330] * 8 + [0.323] * 8 + [0.334] * 76
    run = _place(_prices(values))
    assert run.best_start == T0
    assert run.details["saving"] == 0.0
    assert run.details["cheapest_cost"] < run.details["cost"]


def test_equal_valleys_take_the_earliest() -> None:
    values = [0.33] * 8 + [0.25] * 8 + [0.33] * 16 + [0.249] * 8 + [0.33] * 56
    run = _place(_prices(values), rank=False)
    assert run.best_start == T0 + 8 * QUARTER
