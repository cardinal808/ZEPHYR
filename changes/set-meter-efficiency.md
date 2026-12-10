### An own AC meter per set (step 2: efficiency on the battery screen)

- `zephyr/battery_days` now gives the efficiency of the last 7 days from the sets' own meters, next to the efficiency from the sets' reports, and how many sets have a meter.
- Per set: the efficiency from its own report, from its meter, and its stand-by (what the meter counts while the set rests). With more than one set, *together* covers only the sets with a meter.
- It comes from Home Assistant's hourly statistics of the meter's counters and of the set's own SoC and power sensors.
- Diagnostics: per set meter, the week's efficiency from the meter and from the set, and the stand-by.
