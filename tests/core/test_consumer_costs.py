"""OPDRACHT-verbruik-per-apparaat-kosten: use and costs per consumer (made-up devices)."""

from __future__ import annotations

from datetime import date

import pytest

from zephyr_core.consumer_costs import REST, add_quarter, counter_step, period, prune, quarter_split

NAMES = {"wash": {"name": "Wasmachine", "kind": "washer"}, "heat": {"name": "Warmtepomp", "kind": "heat_pump"}}


def test_a_counter_counts_from_its_second_reading_and_marks_gaps() -> None:
    assert counter_step(None, 10.0).delta is None and counter_step(None, 10.0).basis == 10.0  # counts from now
    assert counter_step(10.0, 10.4).delta == pytest.approx(0.4)
    gone = counter_step(10.0, None)
    assert gone.delta is None and gone.partial and gone.basis == 10.0  # unavailable: keeps the basis
    back = counter_step(10.0, 2.0)
    assert back.delta is None and back.partial and back.basis == 2.0  # went back: from the new reading


def test_a_quarter_at_the_buy_price_with_the_battery_share_and_the_rest() -> None:
    split = quarter_split({"wash": 0.3, "heat": 0.2}, house_kwh=1.0, battery_to_house_kwh=0.5, buy=0.30)
    assert split["wash"] == pytest.approx((0.3, 0.09, 0.15))  # half from the battery, priced all the same
    assert split[REST] == pytest.approx((0.5, 0.15, 0.25))
    assert REST not in quarter_split({"wash": 0.3}, house_kwh=None, battery_to_house_kwh=0.0, buy=0.3)
    assert quarter_split({"wash": 2.0}, house_kwh=1.0, battery_to_house_kwh=0.0, buy=0.3)[REST][0] == 0.0


def test_periods_sum_the_days_heaviest_first() -> None:
    days: dict = {}
    for day in ("2026-12-13", "2026-12-14"):
        add_quarter(days.setdefault(day, {}), quarter_split({"wash": 0.3, "heat": 0.5}, 1.0, 0.0, 0.25))
    add_quarter(days["2026-12-14"], {}, partial=["wash"])
    today = period(days, date(2026, 12, 14), date(2026, 12, 14), NAMES)
    assert today is not None
    assert [r["id"] for r in today["rows"]] == ["heat", "wash"]
    wash = today["rows"][1]
    assert wash["name"] == "Wasmachine" and wash["kwh"] == pytest.approx(0.3) and wash["cost"] == pytest.approx(0.075, abs=0.006)
    assert wash["partial"] is True and "battery_kwh" not in wash
    assert today["rest"] == {"kwh": pytest.approx(0.2), "cost": pytest.approx(0.05, abs=0.006)}
    both = period(days, date(2026, 12, 8), date(2026, 12, 14), NAMES)
    assert both is not None and both["rows"][0]["kwh"] == pytest.approx(1.0)
    assert period(days, date(2026, 11, 1), date(2026, 11, 30), NAMES) is None


def test_four_hundred_days_are_kept() -> None:
    days = {"2025-01-01": {}, "2025-11-10": {}, "2026-12-14": {}}
    prune(days, date(2026, 12, 14))
    assert list(days) == ["2025-11-10", "2026-12-14"]
