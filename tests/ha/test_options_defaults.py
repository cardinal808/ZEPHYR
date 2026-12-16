"""REVIEW-instellingen §4: the HA options window does not store the defaults it shows."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from .conftest import FakeSets
from .test_shadow import P1, _install_with_p1


async def test_saving_the_options_window_keeps_defaults_unstored(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    hass.config_entries.async_update_entry(entry, options={k: v for k, v in entry.options.items() if k != "plan_charge_start_cost"})
    await hass.async_block_till_done()
    assert "plan_charge_start_cost" not in entry.options
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1})
    await hass.async_block_till_done()
    # Shown with its default, not stored: a later new default applies.
    assert "plan_charge_start_cost" not in entry.options
    # A value changed in the window is stored.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1, "plan_charge_start_cost": 0.005})
    await hass.async_block_till_done()
    assert entry.options["plan_charge_start_cost"] == 0.005
    # A value stored before stays, also when set to the default (it was a choice).
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1, "plan_charge_start_cost": 0.01})
    await hass.async_block_till_done()
    assert entry.options["plan_charge_start_cost"] == 0.01
