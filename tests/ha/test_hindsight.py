"""The hindsight plan of yesterday, kept in the day total (VOORSTEL-plan-tegen-werkelijkheid-planner C)."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import FakeSets
from .test_planner import PRICE, _set_prices, _setup


async def test_yesterday_planned_again_in_hindsight(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    from custom_components.zephyr.core.plan_check import day_check

    _set_prices(hass)
    entry = await _setup(hass, fake_sets, freezer, (14, 0), price_entity=PRICE)
    costs = entry.runtime_data.costs
    today = dt_util.now().date()
    day = today.replace(day=1) if today.day > 1 else today  # a day of the current month (kept in memory)
    start = dt_util.as_utc(dt_util.start_of_local_day(day))
    records = []
    for q in range(96):
        buy = 0.10 if q < 24 else 0.40
        records.append(
            {
                "start": (start + timedelta(minutes=15 * q)).isoformat(),
                "buy": buy,
                "sell": buy - 0.05,
                "house_kwh": 0.1,
                "excluded_kwh": 0.0,
                "solar_kwh": 0.0,
                "soc": 20.0,
                "cost": 0.1 * buy,
            }
        )
    costs.current[:0] = records
    costs.days.setdefault(day.isoformat(), {"quarters": 96})
    result = await costs.async_hindsight(day)
    assert result is not None and result["regret"] > 0
    total = costs.days[day.isoformat()]
    assert total["hindsight_regret"] == result["regret"]
    total["ahead_quarters"] = 1  # so the day has a check
    check = day_check(day.isoformat(), total)
    assert check is not None and check["hindsight"]["regret"] == result["regret"]
