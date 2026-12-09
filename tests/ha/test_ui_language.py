"""OPDRACHT-taal-instelling: one language for the texts ZEPHYR makes itself."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from custom_components.zephyr.const import CONF_UI_LANGUAGE
from custom_components.zephyr.language import text_language, text_language_option

from .conftest import FakeSets
from .test_shadow import _install_with_p1, _p1


def _text(hass: HomeAssistant) -> str:
    state = hass.states.get("sensor.zephyr_reason")
    assert state is not None
    return str(state.attributes["text"])


async def test_the_choice_sets_the_language_of_the_reason(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    hass.config.language = "nl"
    entry = await _install_with_p1(hass, fake_sets)
    await _p1(hass, freezer, 300)
    dutch = _text(hass)
    assert text_language(hass, entry.options) == "nl"

    # Live, no reload: the next decision has the English text.
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_UI_LANGUAGE: "en"})
    await hass.async_block_till_done()
    assert entry.runtime_data.control is not None
    await _p1(hass, freezer, 320)
    english = _text(hass)
    assert english != dutch
    assert english == entry.runtime_data.control.result.reason.text("en")

    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_UI_LANGUAGE: "ha"})
    await hass.async_block_till_done()
    await _p1(hass, freezer, 300)
    assert _text(hass) == entry.runtime_data.control.result.reason.text("nl")


def test_an_unknown_value_counts_as_ha() -> None:
    assert text_language_option({CONF_UI_LANGUAGE: "fr"}) == "ha"
    assert text_language_option({}) == "ha"
    assert text_language_option({CONF_UI_LANGUAGE: "en"}) == "en"


async def test_the_panel_gets_the_choice_with_the_snapshot(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """The panel reads its language from zephyr/subscribe (``ui_language``)."""
    from custom_components.zephyr.websocket_api import now_snapshot

    entry = await _install_with_p1(hass, fake_sets)
    await _p1(hass, freezer, 300)
    assert now_snapshot(hass, entry)["ui_language"] == "ha"
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_UI_LANGUAGE: "en"})
    await hass.async_block_till_done()
    assert now_snapshot(hass, entry)["ui_language"] == "en"
