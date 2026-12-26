### The battery saving split as sensors

The costs without a battery and the battery's saving split in trade and in stored solar used later are now sensors of their own with a state class, so they go into the statistics: `sensor.zephyr_costs_no_battery_*`, `sensor.zephyr_savings_trade_*` and `sensor.zephyr_savings_solar_via_battery_*` (today, month, year; this month is on by default).
