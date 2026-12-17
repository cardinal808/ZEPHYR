"""Save a whole list of large consumers in one go, for the tests only.

Audit 5.3 removed the panel's old air-conditioner list and its command ``zephyr/aircos/update``.
Many tests set up several consumers at once, so they keep that command under the same name: it calls
``apply_aircos``, the function ``zephyr/consumers/update`` uses for one consumer. What these tests
check (the list, airco 1's loose options, the weather choice, a field that is not sent) is still
the real storing code.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import ActiveConnection
from homeassistant.core import HomeAssistant, callback

from custom_components.zephyr.ws_settings import _entry, apply_aircos


@websocket_api.websocket_command(
    {
        vol.Required("type"): "zephyr/aircos/update",
        vol.Required("aircos"): [dict],
        vol.Optional("weather_entity"): vol.Any(None, str),
    }
)
@callback
def _save_list(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    entry = _entry(hass)
    assert entry is not None
    aircos = [{"name": "", **item} for item in msg["aircos"]]
    connection.send_result(msg["id"], apply_aircos(hass, entry, aircos, msg))


def register(hass: HomeAssistant) -> None:
    """Add the test command (once per test)."""
    websocket_api.async_register_command(hass, _save_list)
