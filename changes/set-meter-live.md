### An own AC meter per set (step 4: the planner and the small-power measurement)

- With at least 5 days measured at the socket, the planner takes the efficiency from the set's meter by itself, before a chosen history. The stand-by from the meter becomes the set's own use. This is refreshed every hour.
- The small-power measurement checks against the sets' own meters when every set has a power meter, not against the P1. A jump in the house then no longer stops or redoes a step. Each step carries the power at the socket (`meter_w`), and the result says which check it used (`reference`).
- `planner_efficiency.source` in `zephyr/sets` can now also be `meter`.
