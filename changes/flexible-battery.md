### What the batteries do during another planner's blocks

- `zephyr.plan_flexible` with `fixed_blocks` gets the field `battery` (feature `fixed_block_battery`): `free` (as before), `no_charge` (no charging from the grid), `hold` (no charging from the grid and no delivering) or `limit` (charging from the grid at most `battery_max_charge_w`, or `battery_max_charge_a` per phase per set).
- The planner keeps to it in those quarters and may charge the batteries before the block. Live, the control keeps to it as well, also when the plan lags behind a new request: with `hold` the batteries do not feed a charge point that has no meter.
