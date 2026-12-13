"""OPDRACHT-melding-prijsverwachting-vaste-afwijking §1: the repair says the part in words."""

from __future__ import annotations

from custom_components.zephyr.price_forecast_source import _PART_TEXT, offset_part_text


def test_every_part_has_a_text_and_no_raw_key() -> None:
    for part in ("energy_tax", "minus_energy_tax", "energy_tax_incl_vat", "minus_energy_tax_incl_vat", "vat_on_market"):
        for language in ("nl", "en", "de"):
            text = offset_part_text(part, 0.0916, 0.21, language)
            assert part not in text and "{" not in text
    assert set(_PART_TEXT["nl"]) == set(_PART_TEXT["en"])
    assert offset_part_text("vat_on_market", 0.0916, 0.21, "nl") == "btw over de marktprijs (±21 % te hoog)"
    assert offset_part_text("energy_tax", 0.0916, 0.21, "en") == "the energy tax (€ 0.092) too much"
