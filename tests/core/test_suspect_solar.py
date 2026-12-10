"""OPDRACHT-teller-dag-corrigeren (vervolg): no false alarm on a few grey days; a counter jump still found."""

from __future__ import annotations

from datetime import date, timedelta

from zephyr_core.costs import suspect_solar


def _days(values: list[float], first: date = date(2026, 11, 1)) -> dict[str, float]:
    return {(first + timedelta(days=i)).isoformat(): v for i, v in enumerate(values)}


def test_a_better_grey_day_after_four_days_is_not_suspect() -> None:
    solar = _days([0.3, 0.5, 0.6, 0.4, 1.4])
    assert suspect_solar(solar, {"2026-11-05": 1.2}) == []


def test_a_counter_jump_after_thirty_days_is_suspect() -> None:
    solar = _days([1.0 + (i % 3) * 0.5 for i in range(30)] + [139.0])
    found = suspect_solar(solar)
    assert [d["date"] for d in found] == ["2026-12-01"] and found[0]["highest_before_kwh"] == 2.0


def test_the_rules_each_hold_a_day_back() -> None:
    history = [2.0] * 13
    assert suspect_solar(_days([*history, 50.0])) == []  # 13 days: too little ground
    assert suspect_solar(_days([0.5] * 20 + [2.9])) == []  # under 3 kWh
    assert suspect_solar(_days([2.0] * 20 + [10.0]), {"2026-11-21": 6.0}) == []  # follows its forecast
    assert [d["date"] for d in suspect_solar(_days([2.0] * 20 + [10.0]), {"2026-11-21": 4.0})] == ["2026-11-21"]


def test_a_confirmed_day_is_not_reported_and_counts_for_the_days_after() -> None:
    solar = _days([1.0] * 20 + [4.0, 4.5])
    assert [d["date"] for d in suspect_solar(solar)] == ["2026-11-21", "2026-11-22"]
    # Confirmed: the 21st is the highest day before the 22nd, which is then ordinary too.
    assert suspect_solar(solar, confirmed=["2026-11-21"]) == []


def test_a_suspect_day_does_not_raise_the_bar_for_the_days_after() -> None:
    solar = _days([2.0] * 20 + [139.0, 2.0, 60.0])
    assert [d["date"] for d in suspect_solar(solar)] == ["2026-11-21", "2026-11-23"]
