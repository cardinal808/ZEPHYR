"""OPDRACHT-ui-reservering-en-vakantiedata §2: the battery rule of a reservation by hand is the
default of the next one for that charge point, also after it was removed and after a restart."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.zephyr.core.flexible import FlexRequest
from custom_components.zephyr.flexible import FlexibleManager


def _reservation(**rule: object) -> FlexRequest:
    start = dt_util.utcnow() + timedelta(hours=2)
    end = start + timedelta(hours=4)
    return FlexRequest(
        load="reservation_charger",
        energy_kwh=14.8,
        deadline=end,
        max_w=3700.0,
        fixed_blocks=((start, end, 3700.0),),
        origin="manual",
        consumer="charger",
        **rule,  # type: ignore[arg-type]
    )


async def test_the_last_battery_choice_is_kept_per_charge_point(hass: HomeAssistant) -> None:
    manager = FlexibleManager(hass, "test")
    stop = await manager.async_start(lambda: None)
    assert manager.response()["battery_choice"] == {}
    manager.request(_reservation(battery="limit", battery_max_charge_w=1200.0))
    manager.clear("reservation_charger")
    choice = manager.response()["battery_choice"]
    assert choice == {"charger": {"battery": "limit", "battery_max_charge_w": 1200.0, "battery_max_charge_w_per_set": None}}
    # Another planner (EVCC, ZEPHYR Control) does not set the default of a reservation by hand.
    manager.request(replace(_reservation(battery="hold"), origin="evcc"))
    assert manager.response()["battery_choice"]["charger"]["battery"] == "limit"
    await hass.async_block_till_done()
    stop()
    again = FlexibleManager(hass, "test")
    stop = await again.async_start(lambda: None)
    assert again.response()["battery_choice"] == choice
    stop()
