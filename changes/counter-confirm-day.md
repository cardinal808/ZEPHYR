### Fewer false alarms about a day's solar

- A day's solar is only reported as suspect once at least 14 days with solar are known. It must also be above 3 kWh, more than 1.5 × the highest of the 30 days before, and, when a forecast was recorded, more than 2 × the forecast. A few grey December days no longer set it off; a counter jump such as 139 kWh is still found.
- A suspect day no longer raises the bar for the days after it.
- New: *Klopt, niet meer melden* (websocket `zephyr/savings/confirm_day`). A confirmed day is not reported again and counts as an ordinary day afterwards. The confirmed days are kept and are in the diagnostics (`costs.confirmed_days`).
