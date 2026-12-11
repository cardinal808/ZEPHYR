"""OPDRACHT-laadmaximum-per-set-leren: a set's real charging maximum from repeated shortfalls."""

from __future__ import annotations

import pytest

from zephyr_core.charge_ceiling import ChargeCeiling, packs_signature
from zephyr_core.engine import SetView
from zephyr_core.shortfall import QUIET_CAUSES, Sample, ShortfallWatch


def _learned() -> ChargeCeiling:
    c = ChargeCeiling()
    for day, w in (("2026-12-06", 540), ("2026-12-07", 567), ("2026-12-07", 548), ("2026-12-08", 545), ("2026-12-09", 552)):
        assert c.note(day, w, "unknown", 14.0, 0.0)
    return c


def test_five_shortfalls_on_four_days_give_the_median() -> None:
    c = _learned()
    assert c.learned_w() == pytest.approx(548)
    assert c.view()["learned_charge_max_w"] == 548


def test_too_few_or_on_one_day_or_scattered_is_not_learned() -> None:
    c = ChargeCeiling()
    for w in (540, 550, 560):
        c.note("2026-12-06", w, "unknown", 14.0, 0.0)
    assert c.learned_w() is None  # one day
    c = ChargeCeiling()
    for day, w in (("2026-12-06", 400), ("2026-12-07", 800), ("2026-12-08", 600)):
        c.note(day, w, "unknown", 14.0, 0.0)
    assert c.learned_w() is None  # not within ±10 %
    # One outlier among them does not stop it (set 1: 709 between ±820).
    c = ChargeCeiling()
    for day, w in (("2026-12-06", 820), ("2026-12-07", 709), ("2026-12-07", 827), ("2026-12-08", 815)):
        c.note(day, w, "stuck", 12.0, 0.0)
    assert c.learned_w() == pytest.approx(820)


def test_shortfalls_near_full_warm_or_with_solar_do_not_count() -> None:
    c = ChargeCeiling()
    assert not c.note("2026-12-06", 550, "near_full", 14.0, 0.0)
    assert not c.note("2026-12-06", 550, "heat", 38.0, 0.0)
    assert not c.note("2026-12-06", 550, "unknown", 36.0, 0.0)
    assert not c.note("2026-12-06", 550, "unknown", 14.0, 300.0)
    assert c.hits == []


def test_another_pack_makes_it_forget() -> None:
    c = _learned()
    c.check_packs(packs_signature(["A"]))
    assert c.learned_w() is not None
    c.check_packs(packs_signature(["A", "B"]))
    assert c.learned_w() is None and c.forgotten == "packs"
    assert "A" not in str(c.export())  # B18: a hash, no serials


def test_charging_well_above_it_twice_makes_it_forget() -> None:
    c = _learned()
    for t in range(0, 70, 5):
        c.observe(float(t), 700.0)  # 700 ≥ 1.15 × 548
    assert c.over_count == 1 and c.learned_w() is not None
    c.observe(100.0, 500.0)
    for t in range(200, 270, 5):
        c.observe(float(t), 700.0)
    assert c.learned_w() is None and c.forgotten == "over"


def test_export_and_restore() -> None:
    c = _learned()
    c.check_packs(packs_signature(["A"]))
    back = ChargeCeiling.restore(c.export())
    assert back.learned_w() == pytest.approx(548) and back.packs == c.packs


def _sample(at: float, measured: float, soc: float = 22.0) -> Sample:
    return Sample(
        at=at, wall=f"t{at}", direction=1, limit_w=1000.0, measured_w=measured, soc=soc, min_soc=20.0, max_soc=100.0, inv_temp_c=14.0
    )


def test_a_shortfall_at_the_known_maximum_is_set_limit_and_quiet() -> None:
    w = ShortfallWatch()
    w.set_limit_w = 548.0
    for t in range(0, 130, 5):
        w.update(_sample(float(t), 550.0))
    assert w.period is not None and w.period.cause == "set_limit"
    assert "set_limit" in QUIET_CAUSES
    # Far from it: as before.
    w = ShortfallWatch()
    w.set_limit_w = 548.0
    for t in range(0, 130, 5):
        w.update(_sample(float(t), 300.0))
    assert w.period is not None and w.period.cause == "unknown"


def test_the_engine_asks_a_little_more_than_the_learned_value() -> None:
    from conftest import load_fixture
    from zephyr_core.engine import Mode, ZephyrEngine
    from zephyr_core.settings import Settings
    from zephyr_core.zensdk import parse_report

    data = load_fixture("charge_2400")
    data["properties"]["electricLevel"] = 50
    data["properties"]["chargeMaxLimit"] = 1000
    for pack in data["packData"]:
        pack["socLevel"] = 50
    e = ZephyrEngine(Settings(), Mode.FAST_CHARGE)
    e.enable_twin()
    result = None
    for t in range(0, 60, 2):
        view = SetView("1", 1, parse_report(data), True, capacity_kwh=1.92, charge_ceiling=548.0)
        result = e.step(float(t), [view])
    assert result is not None and 500 <= result.setpoint <= 548 * 1.2 + 1


def test_delivering_is_learned_apart_and_new_firmware_forgets_both() -> None:
    c = _learned()
    side = c.deliver_side()
    for day, w in (("2026-12-06", 610), ("2026-12-07", 600), ("2026-12-08", 590)):
        assert side.note(day, w, "unknown", 20.0, 0.0)
    assert side.learned_w() == pytest.approx(600) and c.learned_w() == pytest.approx(548)
    view = c.view()
    assert view["learned_deliver_max_w"] == 600 and view["learned_charge_max_w"] == 548
    back = ChargeCeiling.restore(c.export())
    assert back.deliver is not None and back.deliver.learned_w() == pytest.approx(600)
    c.check_firmware("1022,1022")
    assert c.learned_w() is not None
    c.check_firmware("1030,1022")
    assert c.learned_w() is None and side.learned_w() is None and c.forgotten == "firmware" and side.forgotten == "firmware"
