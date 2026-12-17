"""Repairs that can be fixed from Home Assistant's repairs list.

``set_elsewhere`` (OPDRACHT-andere-integratie-alleen-lezen §3.1): a set of ZEPHYR is also in another
integration while ZEPHYR is live. The fix confirms that the integration(s) only read; ZEPHYR keeps
watching (a second controller drops the confirmation again).
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import data_entry_flow
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .elsewhere import ISSUE_ID, ISSUE_LIVE_WAITS


class ReadOnlyFlow(RepairsFlow):
    """Confirm that the integrations in the repair only read."""

    def __init__(self, integrations: list[str], sets: str) -> None:
        self.integrations = integrations
        self.sets = sets

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> data_entry_flow.FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> data_entry_flow.FlowResult:
        if user_input is not None:
            entry = next((e for e in self.hass.config_entries.async_entries(DOMAIN) if getattr(e, "runtime_data", None)), None)
            elsewhere = entry.runtime_data.elsewhere if entry is not None else None
            if elsewhere is not None:
                for integration in self.integrations:
                    elsewhere.ack(integration, True)
            return self.async_create_entry(data={})
        from .elsewhere import integration_title as title

        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            description_placeholders={"integrations": ", ".join(title(self.hass, d) for d in self.integrations), "sets": self.sets},
        )


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None) -> RepairsFlow:
    if issue_id not in (ISSUE_ID, ISSUE_LIVE_WAITS):
        raise ValueError(f"No fix for {issue_id}")
    data = data or {}
    return ReadOnlyFlow([d for d in str(data.get("integrations") or "").split(",") if d], str(data.get("sets") or ""))
