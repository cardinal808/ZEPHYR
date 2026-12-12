### The plan sensor tells whether the plan is carried out
- The `shadow` attribute of `sensor.zephyr_plan_action` was always `true`, a leftover from when the planner only ran in shadow mode. It now follows the real state, also right after switching live or shadow (issue #588).
- A new attribute `executed` is `true` only when the sets follow the plan: live and in Dynamic forecasting.
