### Water heaters planned as kWh per day
- New kinds *Electric water heater* and *Heat pump water heater*. ZEPHYR plans what is left of their energy for the day in the cheapest hours (or before one or two *Hot at* times), together with the batteries. An electric one may be interrupted, a heat pump one runs in one go.
- Its use per day and its power are learned from its meters, or filled in. Its use no longer goes into the house profile, as it comes into the plan by itself.
- `binary_sensor.zephyr_<id>_run_now` and `sensor.zephyr_<id>_target_power` say when it should run. With *ZEPHYR switches the plug* ZEPHYR switches the chosen switch on and off as planned.
