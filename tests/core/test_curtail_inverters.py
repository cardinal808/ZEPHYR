"""OPDRACHT-afknijpen-meerdere-omvormers: the largest limits, the smallest go off."""

from __future__ import annotations

from zephyr_core.curtail_inverters import (
    BACK_ON_S,
    ESCALATE_S,
    MIN_SWITCH_S,
    Inverter,
    Shedder,
    from_legacy,
    inverters_from_options,
    regulator_percent,
    roles,
)

BIG = Inverter("a", "Dak", "limit", "number.a", 3000.0)
SMALL = Inverter("b", "Schuur", "limit", "number.b", 2000.0)
MICRO = Inverter("c", "Micro", "switch", "switch.c", 800.0)
EXPORT = Inverter("d", "", "export_limit", "switch.d")


def test_the_largest_limit_regulates_and_the_smallest_go_first() -> None:
    regulator, units, export = roles([SMALL, MICRO, BIG, EXPORT])
    assert regulator is BIG and [u.id for u in units] == ["c", "b"] and export == [EXPORT]


def test_the_regulator_follows_the_grid() -> None:
    # 3 kW limit inverter giving 3000 W, 1500 W export, no room: 1450 W = 48 %.
    assert regulator_percent(3000, -1500, 0, 3000) == 48
    # 4000 W export: it alone cannot stop it (0 %).
    assert regulator_percent(3000, -4000, 0, 3000) == 0
    assert regulator_percent(3000, -1500, 2000, 3000) == 100  # the batteries take it first


def _run(
    shedder: Shedder,
    start: float,
    seconds: float,
    grid: float,
    percent: float | None,
    units: list[Inverter],
    has_regulator: bool = True,
    estimate: dict[str, float] | None = None,
) -> list[tuple[float, str, bool]]:
    out = []
    t = start
    while t < start + seconds:
        for unit_id, on in shedder.step(t, True, grid, units, True, percent, has_regulator, estimate or {}):
            out.append((t, unit_id, on))
        t += 10
    return out


def test_only_with_the_regulator_at_zero_the_smallest_goes_off_then_back_on() -> None:
    _, units, _ = roles([BIG, SMALL, MICRO])
    shedder = Shedder()
    # The regulator can still take the surplus: nothing goes off.
    assert _run(shedder, 0, 300, -1500, 48, units) == []
    # At 0 % and still exporting: after a minute the smallest off, a minute later the next.
    changes = _run(shedder, 300, 2 * ESCALATE_S + 20, -2500, 0, units)
    assert [(u, on) for _, u, on in changes] == [("c", False), ("b", False)]
    # The house imports with the regulator at 100 %: the smallest one off goes on again.
    t = 300 + 2 * ESCALATE_S + 20
    changes = _run(shedder, t, MIN_SWITCH_S + BACK_ON_S, 400, 100, units)
    assert [(u, on) for _, u, on in changes][:1] == [("c", True)]
    assert changes[0][0] - t >= BACK_ON_S


def test_without_a_regulator_a_unit_goes_off_only_for_more_export_than_it_gives() -> None:
    switch2k = Inverter("s", "", "switch", "switch.s", 2000.0)
    shedder = Shedder()
    assert _run(shedder, 0, 300, -800, None, [switch2k], has_regulator=False, estimate={"s": 1200}) == []
    changes = _run(shedder, 300, 120, -2500, None, [switch2k], has_regulator=False, estimate={"s": 1200})
    assert [(u, on) for _, u, on in changes] == [("s", False)]


def test_a_positive_price_or_no_permission_brings_all_back() -> None:
    _, units, _ = roles([BIG, SMALL, MICRO])
    shedder = Shedder()
    _run(shedder, 0, 200, -3000, 0, units)
    assert shedder.off
    off = list(shedder.off)
    assert shedder.step(500, False, -3000, units, True, 0, True, {}) == [(u, True) for u in reversed(off)] and not shedder.off
    _run(shedder, 800, 200, -3000, 0, units)  # after the start window of the switch (c)
    assert shedder.off and shedder.step(1100, True, -3000, units, False, 0, True, {})  # the knob off
    assert not shedder.off


def test_the_old_single_inverter_becomes_the_list() -> None:
    items = from_legacy({"curtail_number": "number.limit", "curtail_inverter_w": 5000, "curtail_switch": "switch.export"})
    assert [(i["kind"], i["entity"], i["rated_w"]) for i in items] == [
        ("limit", "number.limit", 5000.0),
        ("export_limit", "switch.export", None),
    ]
    inverters = inverters_from_options({"curtail_inverters": items})
    assert [i.id for i in inverters] == ["inverter_1", "inverter_2"]
    assert from_legacy({}) == []


# OPDRACHT-omvormer-begrenzing-plus-aan-uit: two inverters, each with a limit and a switch.
REG = Inverter("r", "Groot", "limit", "number.r", 3000.0, "switch.r", 190.0)
UNIT = Inverter("u", "Klein", "limit", "number.u", 1500.0, "switch.u", 190.0)


def _go(
    shedder: Shedder, start: float, seconds: float, grid: float, percent: float | None, negative: bool = True
) -> list[tuple[float, str, bool]]:
    out = []
    t = start
    while t < start + seconds:
        for unit_id, on in shedder.step(t, negative, grid, [UNIT], True, percent, True, {}, REG):
            out.append((t, unit_id, on))
        t += 10
    return out


def test_with_switches_the_small_one_goes_off_then_the_regulator_last() -> None:
    from zephyr_core.curtail_inverters import MIN_OFF_S, START_WINDOW_S

    shedder = Shedder()
    # Regulator at 0 %, 380 W export (2 × 190 W at 0 %): first the small one, then the regulator.
    changes = _go(shedder, 0, ESCALATE_S + 20, -380, 0)
    assert [(u, on) for _, u, on in changes] == [("u", False)]
    changes = _go(shedder, ESCALATE_S + 20, MIN_SWITCH_S + ESCALATE_S, -190, 0)
    assert [(u, on) for _, u, on in changes] == [("r", False)] and shedder.off == ["u", "r"]
    t = 2 * ESCALATE_S + MIN_SWITCH_S + 40
    # The house takes 150 W: less than the regulator gives at 0 % (+ margin): stays off.
    assert _go(shedder, t, MIN_OFF_S + BACK_ON_S, 150, 0) == []
    t += MIN_OFF_S + BACK_ON_S
    # 250 W: the regulator on first (250 > 190 + 50), then it starts up: no decision in the window.
    changes = _go(shedder, t, BACK_ON_S + 20, 250, 0)
    assert [(u, on) for _, u, on in changes] == [("r", True)] and shedder.starting("r", changes[0][0])
    t += BACK_ON_S + 20
    assert _go(shedder, t, START_WINDOW_S - 30, -1000, 0) == []
    # A positive price: all on at once.
    assert shedder.step(t + 400, False, -1000, [UNIT], True, 0, True, {}, REG) == [("u", True)] and not shedder.off


def test_at_most_six_switch_changes_an_hour() -> None:
    from zephyr_core.curtail_inverters import MAX_SWITCHES_PER_HOUR

    shedder = Shedder()
    shedder.switches["u"] = [float(t) for t in range(MAX_SWITCHES_PER_HOUR)]
    assert _go(shedder, 100, ESCALATE_S + 20, -380, 0) == [] and "u" in shedder.limited


def test_the_switch_and_minimum_from_the_options() -> None:
    items = [
        {"id": "a", "kind": "limit", "entity": "number.a", "rated_w": 3000, "switch_entity": "switch.a", "min_w": 190},
        {"id": "b", "kind": "switch", "entity": "switch.b", "switch_entity": "switch.x", "min_w": 100},
        {"id": "c", "kind": "limit", "entity": "number.c", "rated_w": 1000, "switch_entity": "number.wrong", "min_w": 5000},
    ]
    a, b, c = inverters_from_options({"curtail_inverters": items})
    assert (a.switch_entity, a.min_w) == ("switch.a", 190.0)
    assert (b.switch_entity, b.min_w) == (None, None)  # only with a limit
    assert (c.switch_entity, c.min_w) == (None, None)
    assert a.as_dict()["switch_entity"] == "switch.a" and "min_w" in c.as_dict()
