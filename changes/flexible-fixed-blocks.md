### Fixed blocks of another planner (EVCC) in the plan

- `zephyr.plan_flexible` takes `fixed_blocks: [{start, end, power_w}]`, with `origin` (for example `evcc`) and `consumer`. ZEPHYR does not move these blocks. It plans the batteries around them: the batteries do not feed the load, do not charge above the grid limit next to it, and the solar the load takes is not left for them. With fixed blocks, `energy_kwh`, `deadline` and `max_w` are optional. New feature `fixed_blocks` in `get_api`.
- A fixed load gets no `target_power` or `run_now` entities, because the other planner steers it.
- The large consumer of such a load (given in `consumer`, or the only charge point) is no longer learned in the profile of loads the battery does not feed, so the car's charging is in the plan once: by the blocks.
- `docs/API.md` describes how to send and clear the blocks.
