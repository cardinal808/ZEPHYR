"""IDEE-huis-op-buitentemperatuur-zonder-meter: the house use against the outdoor temperature."""

from __future__ import annotations

import dataclasses
import random
from datetime import date, timedelta

import pytest

from zephyr_core.house_temperature import (
    COOL,
    HEAT,
    HEAT_COOL,
    MIN_DAYS,
    HouseDay,
    day_delta,
    days_from,
    fit_house,
    shape,
)

START = date(2026, 11, 1)


def _days(n: int = 30, a: float = 1.2, noise: float = 0.5, seed: int = 1) -> list[HouseDay]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        day = START + timedelta(days=i)
        kind = "weekend" if day.weekday() >= 5 else "workday"
        dd = 2.0 + 10.0 * ((i * 7) % 11) / 10  # 2–12 degree days, mixed
        base = 9.0 if kind == "weekend" else 8.0
        kwh = base + a * dd + rng.uniform(-noise, noise)
        # The extra use lands in the night (a heat pump with night setback off): hours 0–5.
        hours = tuple([(kwh - a * dd) / 24 + (a * dd / 6 if h < 6 else 0.0) for h in range(24)])
        out.append(HouseDay(day.isoformat(), kind, dd, 0.0, kwh, hours))
    return out


def test_the_slope_is_learned_with_a_base_per_day_type() -> None:
    fit = fit_house(_days(), HEAT)
    assert fit.active and fit.heat == pytest.approx(1.2, abs=0.1)
    assert fit.base["weekend"] - fit.base["workday"] == pytest.approx(1.0, abs=0.4)
    assert fit.r2 > 0.9


def test_an_outlier_barely_moves_the_slope() -> None:
    days = _days()
    clean = fit_house(days, HEAT).heat
    days[5] = dataclasses.replace(days[5], kwh=days[5].kwh + 15.0)
    fit = fit_house(days, HEAT)
    assert days[5].day in fit.removed
    assert abs(fit.heat - clean) / clean < 0.05


def test_no_line_without_enough_days_or_spread() -> None:
    assert fit_house(_days(MIN_DAYS - 1), HEAT).reason == "too_few_days"
    flat = [dataclasses.replace(d, dd=8.0 + (i % 2)) for i, d in enumerate(_days(12))]
    fit = fit_house(flat, HEAT)
    assert not fit.active and fit.reason == "too_little_spread"


def test_no_line_when_the_temperature_does_not_matter() -> None:
    fit = fit_house(_days(a=0.0, noise=3.0), HEAT)
    assert not fit.active and fit.reason in ("no_slope", "weak")


def test_cooling_on_its_own_and_both() -> None:
    days = [dataclasses.replace(d, cdd=d.dd / 3, dd=0.0, kwh=d.kwh - 1.2 * d.dd + 2.0 * d.dd / 3) for d in _days()]
    fit = fit_house(days, COOL)
    assert fit.active and fit.cool == pytest.approx(2.0, abs=0.2) and fit.heat == 0.0
    assert fit_house(days, HEAT).reason == "too_little_spread"
    assert fit_house(days, HEAT_COOL).cool == pytest.approx(2.0, abs=0.2)


def test_the_correction_is_against_the_days_in_the_profile() -> None:
    days = _days()
    fit = fit_house(days, HEAT).as_dict()
    workdays = sorted((d for d in days if d.kind == "workday"), key=lambda d: d.day)[-20:]
    mean_dd = sum(d.dd for d in workdays) / len(workdays)
    delta = day_delta(fit, days, "workday", mean_dd + 5.0, 0.0)
    assert delta == pytest.approx(5 * fit["kwh_per_degree_day"], abs=0.01)  # ≈ +6 kWh
    assert day_delta({**fit, "active": False}, days, "workday", 20.0, 0.0) is None
    huge = day_delta(fit, days, "workday", mean_dd + 100.0, 0.0)
    assert huge is not None and huge <= sum(d.kwh for d in workdays) / len(workdays) + 1e-9  # bounded


def test_the_shape_is_the_extra_of_cold_days() -> None:
    hours = shape(_days())
    assert hours is not None
    assert sum(hours[:6]) > 0.95 * sum(hours)  # the night
    assert shape(_days(6)) is None  # too few days per third


def test_stored_days_come_back() -> None:
    raw = {d.day: [d.kind, d.dd, d.cdd, d.kwh, list(d.hours)] for d in _days(3)}
    raw["bad"] = ["workday"]
    back = days_from(raw)
    assert [d.day for d in back] == sorted(k for k in raw if k != "bad") and len(back[0].hours) == 24
