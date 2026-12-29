### A large consumer with more power sensors; its extra counters count for the battery too
- A large consumer can have more power sensors (W or kW), e.g. a heat pump's backup heater next to the compressor. ZEPHYR adds them to its power sensor. A sensor that is away keeps its last value for 5 minutes, then counts as 0. A sensor of another consumer is refused.
- The extra kWh counters of a large consumer now also count for what the battery may not feed and for the kWh taken out of the house profile. Before, only the first counter did, so a backup heater ended up in the house profile.
- `zephyr.get_consumers` lists `extra_energy` and `extra_power`; the Stroom view shows each extra power sensor's power. The panel's consumer editor gets the field in a next step.
