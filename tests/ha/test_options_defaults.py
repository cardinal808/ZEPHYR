"""REVIEW-instellingen §4: the HA options window does not store the defaults it shows."""

from __future__ import annotations

from freezegun.api import FrozenDateTimeFactory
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


async def test_the_options_window_has_no_loose_air_conditioner_fields(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    """REVIEW-airco-als-verzamelnaam B: the large consumers are set in the panel only. Audit 5.6: an
    older installation's loose options move into the first consumer at the start."""
    entry = await _install_with_p1(hass, fake_sets)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "excluded_energy_entity": "sensor.airco_kwh"})
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    fields = {str(key) for key in result["data_schema"].schema}
    assert not fields & {"excluded_energy_entity", "excluded_climate_entity", "excluded_hvac_modes"}
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1})
    await hass.async_block_till_done()
    assert "excluded_energy_entity" not in hass.config_entries.async_get_entry(entry.entry_id).options


async def test_the_margin_within_net_metering_is_hidden_once_it_ended_and_kept(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """Net metering ended on 1-1-2027: the options window no longer shows its margin, and saving the
    window keeps the stored amount (the quarters of 2026 are still priced with it)."""
    freezer.move_to("2026-12-15T12:00:00+00:00")
    entry = await _install_with_p1(hass, fake_sets)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "tariff_markup_export_in_saldo": 0.02})
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "tariff_markup_export_in_saldo" in {str(key) for key in result["data_schema"].schema}
    hass.config_entries.options.async_abort(result["flow_id"])
    freezer.move_to("2027-01-02T12:00:00+00:00")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "tariff_markup_export_in_saldo" not in {str(key) for key in result["data_schema"].schema}
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1})
    await hass.async_block_till_done()
    assert hass.config_entries.async_get_entry(entry.entry_id).options["tariff_markup_export_in_saldo"] == 0.02
