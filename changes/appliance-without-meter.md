### Appliances without a power sensor can be planned per run

A dishwasher or washing machine without a smart plug (for example behind Home Connect) could not be planned per run: ZEPHYR asked for a power sensor. Now it can, with the kWh and duration of a run filled in (or the standard of its kind); the run counts half on top of the house profile and starts at its planned time. Other integrations can add such an appliance with the new action `zephyr.add_appliance` (feature `add_appliance`), and `get_appliances` shows the profile as `filled`.
