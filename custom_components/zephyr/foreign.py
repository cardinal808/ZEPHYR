"""Settings that use an entity of another Zendure integration (repair issue and diagnostics).

ZEPHYR reads the sets itself and has its own counters (B44). An entity of another Zendure
integration in a setting either duplicates what ZEPHYR measures (PV of the set counted twice)
or stops working when that integration is removed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .const import (
    CONF_COST_EXPORT_COUNTERS,
    CONF_COST_IMPORT_COUNTERS,
    CONF_P1_ENTITY,
    CONF_P1_EXPORT,
    CONF_P1_IMPORT,
    CONF_SOLAR_ENERGY,
    CONF_SOLAR_POWER,
    DOMAIN,
)
from .settings_schema import FIELDS

ISSUE_ID: Final = "foreign_entities"

ADVICE: Final[dict[str, str]] = {
    CONF_SOLAR_POWER: "remove",
    CONF_SOLAR_ENERGY: "inverter_counter",
    CONF_P1_ENTITY: "p1_meter",
    CONF_P1_IMPORT: "p1_meter",
    CONF_P1_EXPORT: "p1_meter",
    CONF_COST_IMPORT_COUNTERS: "p1_meter",
    CONF_COST_EXPORT_COUNTERS: "p1_meter",
}
"""What to do instead; anything else: a ZEPHYR entity or a source outside the sets."""


METER_FIELDS: Final = frozenset({CONF_P1_ENTITY, CONF_P1_IMPORT, CONF_P1_EXPORT, CONF_COST_IMPORT_COUNTERS, CONF_COST_EXPORT_COUNTERS})
"""Settings that read the grid: a Zendure P1 meter there is fine, only a set's own sensor is not."""
SET_WORDS: Final = ("solarflow", "hyper", "hub", "aio", "ace")
METER_WORDS: Final = re.compile(r"\b(p1|smart meter|3ct|ct|meter)\b")


def _zendure_kind(hass: HomeAssistant, entity_id: str, serials: frozenset[str] = frozenset()) -> str | None:
    """``set``, ``meter`` or ``other`` for an entity of another Zendure integration (by its
    integration or device maker, with a device); None when it is not one. A name alone does not
    count: a template ``sensor.p1_zendure_…`` is the user's own (OPDRACHT-foreign-zendure-p1-meter)."""
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None or entry.platform == DOMAIN:
        return None
    device = dr.async_get(hass).async_get(entry.device_id) if entry.device_id else None
    by_platform = "zendure" in entry.platform.lower()
    by_maker = device is not None and "zendure" in (device.manufacturer or "").lower()
    if not by_platform and not by_maker:
        return None
    if device is None:
        return "other"
    text = " ".join(str(v or "") for v in (device.model, device.name, device.model_id)).lower()
    if device.serial_number and device.serial_number in serials:
        return "set"
    if METER_WORDS.search(text) and not any(word in text for word in SET_WORDS):
        return "meter"
    if any(word in text for word in SET_WORDS):
        return "set"
    return "other"


def _is_zendure(hass: HomeAssistant, entity_id: str, field: str = "", serials: frozenset[str] = frozenset()) -> bool:
    """Report this entity for ``field``: for the grid fields only a set's own sensor, else any
    entity of another Zendure integration that belongs to a device."""
    kind = _zendure_kind(hass, entity_id, serials)
    if kind is None:
        return False
    if field in METER_FIELDS:
        return kind == "set"
    return True


def foreign_entities(hass: HomeAssistant, options: Mapping[str, Any]) -> list[dict[str, str]]:
    """Every setting that points to an entity of another Zendure integration."""
    found: list[dict[str, str]] = []
    serials = frozenset(
        str(coordinator.serial)
        for e in hass.config_entries.async_loaded_entries(DOMAIN)
        for coordinator in getattr(getattr(e, "runtime_data", None), "coordinators", {}).values()
    )
    for field in FIELDS:
        if field.kind not in ("entity", "entities"):
            continue
        value = options.get(field.key)
        ids = value if isinstance(value, list) else [value] if isinstance(value, str) and value else []
        for entity_id in ids:
            if _is_zendure(hass, entity_id, field.key, serials):
                found.append({"setting": field.key, "entity": entity_id, "advice": ADVICE.get(field.key, "replace")})
    return found


def check(hass: HomeAssistant, options: Mapping[str, Any]) -> list[dict[str, str]]:
    """Create or remove the repair issue; returns what was found."""
    found = foreign_entities(hass, options)
    if not found:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_ID)
        return found
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_ID,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_ID,
        translation_placeholders={"entities": "\n".join(f"- {f['setting']}: {f['entity']}" for f in found)},
    )
    return found
