### The plan shows charging blocks of other planners and why the battery plan moved for them

Charging blocks another planner hands over (EVCC, ZEPHYR Control, an automation, via `zephyr.plan_flexible` with `fixed_blocks`) were counted in the plan, but only visible for a charger set up as a consumer. The plan view now lists every such block (name, who planned it, power, energy, expected cost, battery rule) and marks its quarters. *Why this plan* gets two new notes: the battery does not charge (or deliver) in a block because of its battery rule, and battery charging moved because of a block.
