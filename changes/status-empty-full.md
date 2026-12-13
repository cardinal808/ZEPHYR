### Status *Empty* and *Full* instead of *Hold*

- `sensor.zephyr_action` has two new states: `empty` (*Empty*) when the battery delivers nothing because every set is at its minimum, also while the plan says hold, and `full` (*Full*) when it charges nothing because every set is full. Before, both showed `hold`. Automations that test for `hold` may need these too.
- In the plan, a quarter that holds with the battery at its minimum is shown as *Battery empty*, like a deliver quarter without energy.
- `sensor.zephyr_plan_action` stays the planner's choice (H).
