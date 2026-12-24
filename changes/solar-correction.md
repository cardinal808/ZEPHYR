### Option: correct the solar forecast from your own production

A new setting under Sources → Solar, *Correct the solar forecast* (off by default). ZEPHYR learns once a day, from Home Assistant's statistics and its own record, the most your panels ever gave per hour and week of the year (shade, orientation, an inverter that clips) and how far the forecast was off per month and per hour. With the option on, the planner plans with the forecast cut and corrected by that. The diagnostics show the forecast and the correction side by side, also while the option is off.
