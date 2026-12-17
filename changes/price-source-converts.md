### Price sources with VAT or in cents can be chosen in the panel

- A market price sensor with VAT or in cents is no longer grey in *Settings → Sources → Prices*: it can be chosen, with the chip *ZEPHYR takes the VAT off* or *ZEPHYR turns cents into euros*. ZEPHYR already did that conversion since the backend change; the panel did not let you pick such a source.
- *This source is all-in already* only shows for a source with a markup. For a source with only VAT it would also take off markup and energy tax, which makes the price far too low.
- A source that cannot be chosen now says why, also before anything is chosen, with *How to make a bare sensor*. When no bare source is found, the panel points to Home Assistant's own Nord Pool integration.
