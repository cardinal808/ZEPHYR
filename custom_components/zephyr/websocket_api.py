"""Websocket commands for the panel (SPEC-ui §3).

UI-1: ``zephyr/subscribe`` sends a snapshot of *now* and then an update at
most every 2 s while something changes. Units are SI and times ISO (UTC); the
panel formats them. Sign convention: battery + = charging, grid + = import.

The commands live in ``ws_*.py`` per screen (audit §4); this module registers them and keeps
the names other modules and tests import from here.
"""

from __future__ import annotations

from homeassistant.components.websocket_api import async_register_command
from homeassistant.core import HomeAssistant, callback

from .ws_common import _entry
from .ws_consumers import (
    ws_consumers,
    ws_consumers_merge,
    ws_consumers_order,
    ws_consumers_remove,
    ws_consumers_update,
    ws_consumers_weather,
)
from .ws_now import _excluded, now_snapshot, ws_plan, ws_subscribe
from .ws_sets import (
    sets_view,
    ws_battery_days,
    ws_elsewhere,
    ws_elsewhere_ack,
    ws_meter_history,
    ws_meter_history_status,
    ws_meter_history_use,
    ws_peak,
    ws_sets,
    ws_sets_offgrid,
    ws_sets_update,
)
from .ws_settings import (
    settings_view,
    tariff_country,
    ws_curtail_inverters_update,
    ws_price_forecast,
    ws_price_forecast_sources,
    ws_price_sources,
    ws_settings_get,
    ws_settings_set,
    ws_tariff_options,
)
from .ws_tools import (
    ws_appliances,
    ws_appliances_clear,
    ws_appliances_plan,
    ws_appliances_remove,
    ws_appliances_update,
    ws_costs_csv,
    ws_self_use,
    ws_self_use_start,
    ws_self_use_stop,
    ws_small_power,
    ws_small_power_start,
    ws_small_power_stop,
)
from .ws_views import (
    events_view,
    savings_view,
    stroom_view,
    ws_events,
    ws_house_layout,
    ws_house_picture,
    ws_house_picture_delete,
    ws_house_picture_upload,
    ws_plan_check,
    ws_savings,
    ws_savings_backfill,
    ws_savings_confirm_day,
    ws_savings_repair_day,
    ws_stroom,
)

__all__ = [
    "_entry",
    "_excluded",
    "async_setup",
    "events_view",
    "now_snapshot",
    "savings_view",
    "sets_view",
    "settings_view",
    "stroom_view",
    "tariff_country",
]


@callback
def async_setup(hass: HomeAssistant) -> None:
    async_register_command(hass, ws_subscribe)
    async_register_command(hass, ws_plan)
    async_register_command(hass, ws_sets_update)
    async_register_command(hass, ws_price_sources)
    async_register_command(hass, ws_price_forecast)
    async_register_command(hass, ws_price_forecast_sources)
    async_register_command(hass, ws_sets)
    async_register_command(hass, ws_sets_offgrid)
    async_register_command(hass, ws_battery_days)
    async_register_command(hass, ws_meter_history)
    async_register_command(hass, ws_meter_history_status)
    async_register_command(hass, ws_meter_history_use)
    async_register_command(hass, ws_elsewhere)
    async_register_command(hass, ws_elsewhere_ack)
    async_register_command(hass, ws_peak)
    async_register_command(hass, ws_settings_get)
    async_register_command(hass, ws_settings_set)
    async_register_command(hass, ws_tariff_options)
    async_register_command(hass, ws_events)
    async_register_command(hass, ws_savings)
    async_register_command(hass, ws_plan_check)
    async_register_command(hass, ws_savings_backfill)
    async_register_command(hass, ws_savings_confirm_day)
    async_register_command(hass, ws_savings_repair_day)
    async_register_command(hass, ws_stroom)
    async_register_command(hass, ws_house_layout)
    async_register_command(hass, ws_house_picture)
    async_register_command(hass, ws_house_picture_upload)
    async_register_command(hass, ws_house_picture_delete)
    async_register_command(hass, ws_appliances_update)
    async_register_command(hass, ws_appliances_remove)
    async_register_command(hass, ws_appliances)
    async_register_command(hass, ws_appliances_plan)
    async_register_command(hass, ws_appliances_clear)
    async_register_command(hass, ws_costs_csv)
    async_register_command(hass, ws_consumers)
    async_register_command(hass, ws_consumers_update)
    async_register_command(hass, ws_consumers_weather)
    async_register_command(hass, ws_consumers_remove)
    async_register_command(hass, ws_consumers_merge)
    async_register_command(hass, ws_consumers_order)
    async_register_command(hass, ws_curtail_inverters_update)
    async_register_command(hass, ws_self_use)
    async_register_command(hass, ws_self_use_start)
    async_register_command(hass, ws_self_use_stop)
    async_register_command(hass, ws_small_power)
    async_register_command(hass, ws_small_power_start)
    async_register_command(hass, ws_small_power_stop)
