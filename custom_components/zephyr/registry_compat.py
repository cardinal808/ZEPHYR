"""Device registry calls that work on every Home Assistant ZEPHYR supports.

Since Core 2026.8 a device belongs to one config entry and at most one subentry
(``DeviceEntry.config_entry_id`` / ``config_subentry_id``), is found with
``async_get_device_by_identifier`` and moved with ``async_update_device(new_config_subentry_id=…)``.
The older calls (``async_get_device``, ``config_entries_subentries``, ``add_/remove_config_…``) warn
there and stop working in 2027.8 / 2027.10 (issue #759). ``hacs.json`` still allows 2026.1, where
only the older calls exist; every use goes through these helpers so both work.
"""

from __future__ import annotations

import inspect
from typing import Any


def device_entry_ids(device: Any) -> list[str]:
    """The device's config entries: ``config_entry_id`` on newer HA, ``config_entries`` on older."""
    one = getattr(device, "config_entry_id", None)
    if one:
        return [one]
    return list(getattr(device, "config_entries", ()) or ())


def device_by_identifier(registry: Any, identifier: tuple[str, str], entry_id: str) -> Any:
    """The device of ``entry_id`` with this identifier, or None."""
    lookup = getattr(registry, "async_get_device_by_identifier", None)
    if lookup is not None:
        return lookup(identifier, entry_id)
    device = registry.async_get_device(identifiers={identifier})
    return device if device is not None and entry_id in device_entry_ids(device) else None


def device_subentries(device: Any, entry_id: str) -> set[str | None]:
    """The subentries of ``entry_id`` the device belongs to (``None``: the entry itself)."""
    if getattr(device, "config_entry_id", None) is not None and hasattr(device, "config_subentry_id"):
        return {device.config_subentry_id} if device.config_entry_id == entry_id else set()
    return set((getattr(device, "config_entries_subentries", None) or {}).get(entry_id, set()))


def move_device_to_subentry(registry: Any, device_id: str, entry_id: str, subentry_id: str) -> None:
    """Put the device under ``subentry_id`` of ``entry_id``, and off the entry itself."""
    if "new_config_subentry_id" in inspect.signature(registry.async_update_device).parameters:
        registry.async_update_device(device_id, new_config_subentry_id=subentry_id)
        return
    registry.async_update_device(device_id, add_config_entry_id=entry_id, add_config_subentry_id=subentry_id)
    registry.async_update_device(device_id, remove_config_entry_id=entry_id, remove_config_subentry_id=None)
