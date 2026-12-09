### Shortfall: "nearly full" instead of "heat"
- A set that charges less than asked at 85 % or more is now *nearly full* (the set slows down charging itself), not *heat*. No notification in Home Assistant, a restart does not help.
- "Warmer than at the start" only counts as heat when the set is really warm: inverter from 35 °C, pack from 30 °C. An inverter going from 24 to 34 °C while charging is normal.
- The packs' SOC at the start of a shortfall is kept over a restart.
