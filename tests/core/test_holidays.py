"""Dutch public holidays and an off-peak rate on them (a fixed contract)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from zephyr_core.costs import FixedAmounts, Tariffs
from zephyr_core.holidays import easter, nl_holidays


def test_easter_and_the_dutch_holidays() -> None:
    assert [easter(y) for y in (2025, 2026, 2027)] == [date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28)]
    days = nl_holidays(2027)
    assert date(2027, 3, 29) in days  # Easter Monday
    assert date(2027, 4, 27) in days  # King's Day (a Tuesday)
    assert date(2027, 5, 6) in days and date(2027, 5, 17) in days  # Ascension Day, Whit Monday
    assert {date(2027, 1, 1), date(2027, 12, 25), date(2027, 12, 26)} <= days and len(days) == 7
    assert date(2025, 4, 26) in nl_holidays(2025)  # the 27th was a Sunday


def test_a_holiday_is_off_peak_all_day_when_chosen() -> None:
    """Christmas Day 2026 is a Friday: a weekday, so normal rate by day unless holidays count."""
    amounts = FixedAmounts(supply=0.25, supply_offpeak=0.20, feed_in=0.05)
    noon = datetime(2026, 12, 25, 11, 0, tzinfo=UTC)
    plain = Tariffs(energy_tax=0.1, vat=21.0, fixed=amounts)
    assert not plain.offpeak(noon)
    with_days = Tariffs(energy_tax=0.1, vat=21.0, fixed=amounts, offpeak_days=tuple(d.isoformat() for d in nl_holidays(2026)))
    assert with_days.offpeak(noon) and with_days.buy(0.0, noon) < plain.buy(0.0, noon)
    assert not with_days.offpeak(datetime(2026, 12, 24, 11, 0, tzinfo=UTC))  # Christmas Eve: a workday
