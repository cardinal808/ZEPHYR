"""Shared helpers of the websocket commands.

Split off from websocket_api.py without a change in behaviour (audit §4).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Final

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
)

if TYPE_CHECKING:
    from . import ZephyrConfigEntry


THROTTLE_S: Final = 2.0


def _entry(hass: HomeAssistant) -> ZephyrConfigEntry | None:
    entries = [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.runtime_data.control is not None]
    return entries[0] if entries else None


def _iso(moment: datetime | None) -> str | None:
    return None if moment is None else dt_util.as_utc(moment).isoformat()


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


def _can_cool(hass: HomeAssistant, climate: str | None) -> bool:
    state = hass.states.get(climate) if climate else None
    return state is not None and "cool" in (state.attributes.get("hvac_modes") or [])
