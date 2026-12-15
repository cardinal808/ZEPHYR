"""Why the plan changed (OPDRACHT-temperatuurcorrectie-wh-als-kwh §3.5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from zephyr_core.plan_change import explain, keep, summarize

START = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@dataclass
class Slot:
    start: datetime
    buy: float
    load_kwh: float
    solar_kwh: float = 0.0
    indicative: bool = False
    excluded_kwh: float = 0.0
    appliance_kwh: float = 0.0


@dataclass
class Step:
    energy_after: float
    grid_charged: float = 0.0


def _plan(
    load_tomorrow: float = 0.25, charge_at_22: bool = True, solar: float = 0.0, buy_tomorrow: float = 0.30, indicative: bool = False
) -> tuple[list[Slot], list[Step], list[str]]:
    slots, steps, actions = [], [], []
    for q in range(96 + 48):
        start = START + timedelta(minutes=15 * q)
        tomorrow = start.date() > START.date()
        slots.append(Slot(start, buy_tomorrow if tomorrow else 0.25, load_tomorrow if tomorrow else 0.25, solar, indicative and tomorrow))
        charging = charge_at_22 and start.hour == 22
        steps.append(Step(2.0, 1.0 if charging else 0.0))
        actions.append("charge" if charging else "deliver" if start.hour >= 17 else "standby")
    return slots, steps, actions


def _summary(reason: str = "replan", temp: float | None = None, **kwargs: object) -> dict[str, object]:
    slots, steps, actions = _plan(**kwargs)  # type: ignore[arg-type]
    return summarize(slots, steps, actions, UTC, 2.0, reason, (lambda d: temp) if temp is not None else None)


def test_less_use_tomorrow_by_the_temperature_takes_the_charge_away() -> None:
    before = _summary(temp=0.0)
    after = _summary(temp=-15.0, load_tomorrow=0.25 - 15 / 96, charge_at_22=False)
    change = explain(before, after)
    assert change is not None and change["why"] == "plan_changed"
    assert change["cause"] == "load_forecast" and change["reason"] == "temperature"
    assert change["day"] == "2026-12-16" and change["was"] == 24.0 and change["now"] == 9.0
    assert change["grid_charge_kwh"] == [8.0, 0.0]  # 22:00 today and tomorrow


def test_no_clear_change_says_nothing() -> None:
    assert explain(_summary(), _summary(load_tomorrow=0.26)) is None


def test_the_other_causes() -> None:
    assert explain(_summary(), _summary(reason="settings", charge_at_22=False))["cause"] == "settings"  # type: ignore[index]
    solar = explain(_summary(), _summary(solar=0.05, charge_at_22=False))
    assert solar is not None and solar["cause"] == "solar_forecast"
    prices = explain(_summary(indicative=True), _summary(charge_at_22=False))
    assert prices is not None and prices["cause"] == "prices" and prices["new"] is True
    cheaper = explain(_summary(), _summary(buy_tomorrow=0.40, charge_at_22=False))
    assert cheaper is not None and cheaper["cause"] == "prices" and cheaper["now"] == 0.4


def test_the_last_two_are_kept() -> None:
    history: list[dict[str, object]] = []
    for n in range(3):
        keep(history, {"n": n})
    assert history == [{"n": 1}, {"n": 2}]
