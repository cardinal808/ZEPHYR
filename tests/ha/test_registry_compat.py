"""Issue #759: the device registry calls work on HA ≥ 2026.8 without its deprecated API, and the
deprecated calls are only used (for HA < 2026.8) inside ``registry_compat``."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from custom_components.zephyr.registry_compat import (
    device_by_identifier,
    device_entry_ids,
    device_subentries,
    move_device_to_subentry,
)


class NewRegistry:
    """The shape of HA ≥ 2026.8: lookup per config entry, one subentry, moving with ``new_…``."""

    def __init__(self, device: Any) -> None:
        self.device = device
        self.calls: list[dict[str, Any]] = []

    def async_get_device_by_identifier(self, identifier: tuple[str, str], config_entry_id: str) -> Any:
        return self.device if identifier in self.device.identifiers and config_entry_id == self.device.config_entry_id else None

    def async_get_device(self, **_kwargs: Any) -> Any:  # deprecated there: must not be called
        raise AssertionError("deprecated async_get_device called")

    def async_update_device(self, device_id: str, *, new_config_subentry_id: Any = None, name: Any = None) -> None:
        self.calls.append({"device_id": device_id, "new_config_subentry_id": new_config_subentry_id})


class OldRegistry:
    """The shape of HA < 2026.8 (``hacs.json`` allows 2026.1)."""

    def __init__(self, device: Any) -> None:
        self.device = device
        self.calls: list[dict[str, Any]] = []

    def async_get_device(self, identifiers: set[tuple[str, str]]) -> Any:
        return self.device if identifiers <= self.device.identifiers else None

    def async_update_device(self, device_id: str, **kwargs: Any) -> None:
        self.calls.append(kwargs)


def test_new_home_assistant() -> None:
    device = SimpleNamespace(id="d1", identifiers={("zephyr", "SN")}, config_entry_id="e1", config_subentry_id=None)
    registry = NewRegistry(device)
    assert device_by_identifier(registry, ("zephyr", "SN"), "e1") is device
    assert device_by_identifier(registry, ("zephyr", "SN"), "other") is None
    assert device_entry_ids(device) == ["e1"] and device_subentries(device, "e1") == {None}
    move_device_to_subentry(registry, "d1", "e1", "sub1")
    assert registry.calls == [{"device_id": "d1", "new_config_subentry_id": "sub1"}]


def test_old_home_assistant() -> None:
    device = SimpleNamespace(
        id="d1", identifiers={("zephyr", "SN")}, config_entries={"e1"}, config_entries_subentries={"e1": {None, "sub1"}}
    )
    registry = OldRegistry(device)
    assert device_by_identifier(registry, ("zephyr", "SN"), "e1") is device
    assert device_by_identifier(registry, ("zephyr", "SN"), "other") is None
    assert device_subentries(device, "e1") == {None, "sub1"}
    move_device_to_subentry(registry, "d1", "e1", "sub1")
    assert registry.calls == [
        {"add_config_entry_id": "e1", "add_config_subentry_id": "sub1"},
        {"remove_config_entry_id": "e1", "remove_config_subentry_id": None},
    ]


def test_the_deprecated_calls_are_only_in_registry_compat() -> None:
    root = Path(__file__).parents[2] / "custom_components" / "zephyr"
    deprecated = (
        "async_get_device(",
        "config_entries_subentries",
        "add_config_entry_id",
        "remove_config_entry_id",
        "add_config_subentry_id",
        "remove_config_subentry_id",
        "primary_config_entry",
    )
    found = [
        f"{path.relative_to(root)}: {word}"
        for path in root.rglob("*.py")
        if path.name != "registry_compat.py"
        for word in deprecated
        if word in path.read_text(encoding="utf-8")
    ]
    assert found == []
