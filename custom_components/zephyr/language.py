"""OPDRACHT-taal-instelling: the language of the texts ZEPHYR makes itself.

One option for the whole ZEPHYR (``ui_language``): ``ha`` follows Home Assistant's language,
``nl`` or ``en`` fix it. Entity names, state translations, the options flow and repairs stay
with Home Assistant (``translations/*.json`` and the language of the user's profile).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_UI_LANGUAGE, UI_LANGUAGE_HA, UI_LANGUAGES


def text_language_option(options: Mapping[str, Any]) -> str:
    """The stored choice; an unknown value counts as ``ha``."""
    value = options.get(CONF_UI_LANGUAGE)
    return str(value) if value in UI_LANGUAGES else UI_LANGUAGE_HA


def text_language(hass: HomeAssistant, options: Mapping[str, Any]) -> str:
    """The language for ZEPHYR's own texts: the choice, or Home Assistant's (``nl``, ``en``, …)."""
    choice = text_language_option(options)
    return choice if choice != UI_LANGUAGE_HA else str(hass.config.language or "en")
