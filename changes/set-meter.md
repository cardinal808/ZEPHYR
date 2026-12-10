### An own AC meter per set (step 1: settings and check)

- Per set an optional AC meter in front of it, for example a smart plug: power as one signed sensor or as separate charge and deliver sensors, energy counters in and out, and optionally a SoC sensor for the history. Saved with `zephyr/sets/update` (`meter`, or `null` to remove it), without a reload.
- `zephyr/sets` shows the meter per set with a check per field: the unit, the state class, the sign compared with the set's own report, a difference with that report, and since when the counters have history in Home Assistant.
- When the meter and the set's report differ by more than 10 % and 30 W for 10 minutes, `set_meter_mismatch` goes into the log. It shows only in the diagnostics, without a notice.
- Diagnostics: `set_meters` per set, without entity names.
