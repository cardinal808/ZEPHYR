### Hindsight: how well yesterday could have gone

Every night at 04:07 ZEPHYR plans the day before again with everything that was measured (the real use, solar and prices, the same battery and settings, from the same state of charge). The difference between the measured costs and these optimal costs is what the day lost to forecasts and decisions (the regret). It is in the plan check, the diagnostics and the attributes of `sensor.zephyr_plan_check_yesterday` (`hindsight`). On a slow system the plan may take at most a minute, otherwise that day is left out.
