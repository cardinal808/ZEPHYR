### Price forecast: a fixed offset is reported only after three runs, in words, with advice that fits the source

- The notice *Price forecast is off by a fixed amount* now needs the same offset on the first day of three runs in a row, not one: a forecast may simply be high for a day.
- It says what the offset looks like in words (the energy tax, with or without VAT, too much or too little; VAT on the market price) instead of an internal key.
- For jeroen.nl it points to the settings of ha-jeroen-nl. For DynTarNL and EpexPredictor, which ZEPHYR fetches itself, it says nothing needs changing. Such a source that is ±21 % high is a forecast that was high, not VAT: that only shows in the diagnostics, without a notice.
- The diagnostics show per source the last three runs (median, ratio, one-sidedness, part).
