"""The sets' charge curve (27-12): full sets drop out, the last part goes slower."""

from __future__ import annotations

import pytest

from zephyr_core.charge_curve import CurveSet, charge_curve, kw_at, taper
from zephyr_core.planner import Battery, PlannerSettings, Slot, plan


def test_taper() -> None:
    assert taper(90) == 1.0 and taper(95) == 1.0
    assert taper(100) == pytest.approx(0.15)
    assert 0.15 < taper(98) < 1.0


def test_fast_sets_fill_first_then_only_the_slow_ones_charge() -> None:
    """Two sets of 2400 W and two of 1200 W, same capacity, at 20 %: 7.2 kW until the fast ones
    are full, then 2.4 kW, running down near full."""
    sets = [CurveSet(2.88, 20, 10, 100, 2.4)] * 2 + [CurveSet(2.88, 20, 10, 100, 1.2)] * 2
    curve = charge_curve(sets, 0.93)
    assert curve and curve[0][1] == pytest.approx(7.2)
    start = sum(0.1 * 2.88 for _ in range(4))
    usable = 4 * 0.9 * 2.88
    assert kw_at(curve, start + 0.1) == pytest.approx(7.2, abs=0.05)
    # The fast sets are full after about 1.2 h (2.6 kWh each); the slow ones have 1.3 kWh each by then.
    middle = kw_at(curve, start + 8.0)
    assert middle is not None and middle == pytest.approx(2.4, abs=0.1)
    near_full = kw_at(curve, usable - 0.02)
    assert near_full is not None and near_full < 1.0
    assert kw_at(curve, start / 2) == pytest.approx(7.2)  # below the energy now: every set has room


def test_one_set_that_never_reaches_the_taper_needs_no_curve() -> None:
    assert charge_curve([CurveSet(5.0, 20, 10, 90, 2.4)]) == ()
    assert charge_curve([]) == ()


def test_the_planner_starts_charging_earlier_with_the_curve() -> None:
    """A cheap block of 3 h before a dear day: with one power the plan starts late in the block;
    with the slow last part it starts earlier, to be full when the price rises."""
    slots = [Slot(0.25, 0.10 if 12 <= q < 32 else 0.40, 0.05, 0.05, 0.0) for q in range(64)]
    sets = [CurveSet(2.88, 20, 10, 100, 2.4), CurveSet(2.88, 20, 10, 100, 1.2)]
    usable = 2 * 0.9 * 2.88
    flat = Battery(usable, 3.6, 3.6, 0.93, 0.93)
    curved = Battery(usable, 3.6, 3.6, 0.93, 0.93, charge_curve=charge_curve(sets, 0.93))
    energy = 2 * 0.1 * 2.88
    without = plan(slots, flat, energy, PlannerSettings())
    with_curve = plan(slots, curved, energy, PlannerSettings())
    first = lambda p: next(i for i, a in enumerate(p.actions) if a.value == "L")  # noqa: E731
    assert first(with_curve) <= first(without)
    charged = lambda p: sum(s.grid_charged for s in p.steps[12:32])  # noqa: E731
    assert charged(with_curve) == pytest.approx(charged(without), abs=0.3)
