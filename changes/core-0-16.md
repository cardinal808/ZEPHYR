### Tariffs: core 0.16 (supplier options such as Frank *Slim Terugleveren*)

- The tariff table now needs core 0.16; ZEPHYR has it, so the notice *The tariff table asks for a newer ZEPHYR* goes away after the update and the newest table is used again.
- A supplier can offer options. Frank Energie offers *Slim Terugleveren*: about 15 % of the market price on top of the export price by day, with VAT on top of the bonus, up to 7,500 kWh per calendar year, not on export from the battery. Off by default; it can be turned on per installation (`zephyr/tariffs/options`, applied without a restart). `zephyr/settings/get` shows the options of the chosen supplier (`tariff_options`). The switch in the panel follows.
- The tariff table shipped with ZEPHYR is the one of 11 December 2026 (core 0.16).
- When a chosen option is no longer offered by the supplier in the current period, a notice says so and the prices are computed without it.
