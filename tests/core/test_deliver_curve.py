"""27-12: the deliver curve: fast sets reach their minimum first, then only the slow ones deliver."""

from __future__ import annotations

import pytest

from zephyr_core.charge_curve import CurveSet, deliver_curve, kw_at, slot_deliver_kw
from zephyr_core.planner import Action, Battery, PlannerSettings, Slot, plan

# Two sets of 1.8 kW and two of 1.2 kW, 5.76 kWh each, at 80 % with a minimum of 15 %.
SETS = [
    CurveSet(5.76, 80, 15, 100, 2.4, 1.8),
    CurveSet(5.76, 80, 15, 100, 2.4, 1.8),
    CurveSet(5.76, 80, 15, 100, 1.2, 1.2),
    CurveSet(5.76, 80, 15, 100, 1.2, 1.2),
]


def test_fast_sets_empty_first_then_only_the_slow_ones_deliver() -> None:
    curve = deliver_curve(SETS, 0.93)
    now = 4 * 0.65 * 5.76
    assert kw_at(curve, now) == pytest.approx(6.0)
    assert kw_at(curve, now + 1) == pytest.approx(6.0)  # above now: every set has energy
    # The fast sets are empty after 0.65 × 5.76 × 0.93 / 1.8 h; the slow ones lost two thirds of that.
    hours = 0.65 * 5.76 * 0.93 / 1.8
    left = 2 * (0.65 * 5.76 - 1.2 * hours / 0.93)
    assert kw_at(curve, left - 0.05) == pytest.approx(2.4)
    assert kw_at(curve, left + 0.3) == pytest.approx(6.0)
    assert kw_at(curve, 0.0) == 0.0
    # The slot's mean power is the curve's, at most the one deliver power.
    assert slot_deliver_kw(curve, 6.0, 0.93, now, 0.25) == pytest.approx(6.0)
    assert slot_deliver_kw(curve, 6.0, 0.93, left - 0.5, 0.25) == pytest.approx(2.4)


def test_sets_that_empty_together_need_no_curve() -> None:
    same = [CurveSet(5.76, 80, 15, 100, 2.4, 1.8), CurveSet(5.76, 80, 15, 100, 2.4, 1.8)]
    assert deliver_curve(same) == ()
    assert deliver_curve([]) == ()


def test_the_planner_sells_no_more_than_the_sets_can_deliver() -> None:
    """Evening prices: the plan with one power counts 6 kW to the end; with the curve the power
    drops once the fast sets are empty, so the plan exports less in the last dear quarters."""
    slots = [Slot(0.25, 0.20, 0.45 if 4 <= q < 16 else 0.05, 0.0, 0.0) for q in range(32)]
    usable = 4 * 0.85 * 5.76
    energy = 4 * 0.65 * 5.76
    settings = PlannerSettings(allow_export=True)
    flat = Battery(usable, 7.2, 6.0, 0.93, 0.93)
    curved = Battery(usable, 7.2, 6.0, 0.93, 0.93, deliver_curve=deliver_curve(SETS, 0.93))
    without, with_curve = plan(slots, flat, energy, settings), plan(slots, curved, energy, settings)
    exported = lambda p: [s.delivered for s in p.steps]  # noqa: E731
    assert max(exported(with_curve)) <= 6.0 * 0.25 + 1e-6
    # Without the curve the plan thinks 6 kW holds: more in the dear quarters than the sets give.
    assert sum(exported(without)[4:16]) > sum(exported(with_curve)[4:16])
    # With the curve: once the fast sets are empty, at most the slow sets' 2.4 kW a quarter.
    late = [s for s, a in zip(with_curve.steps, with_curve.actions, strict=True) if a is Action.EXPORT][-1]
    assert late.delivered <= 2.4 * 0.25 + 1e-6
