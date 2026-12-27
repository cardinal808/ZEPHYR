### Plan against reality as a sensor, and cost per quarter in the plan

New sensor `sensor.zephyr_plan_check_yesterday`: yesterday's costs measured minus what the day-ahead plan expected (€, + = dearer than planned), with the day's check (use, solar, import, export and costs expected and measured, the errors and the quarters not executed) as attributes. The plan's timeline in `zephyr.get_plan` now gives the cost per quarter.
