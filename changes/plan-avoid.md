### New action `zephyr.plan_avoid`: expensive moments where a load is better off or lower

- ZEPHYR Control can ask where switching the air conditioner off (or lowering it) really saves money. ZEPHYR judges each block with the whole battery plan, so it does not pick the highest market price when the battery delivers then anyway. The energy comes back right after the block, and the plan counts with both.
- Limits per block, per day and between blocks, a minimum saving, `off` or `lower`. The blocks are kept over a restart, are in `zephyr.get_plan`, and the event `zephyr_avoid_changed` tells when they move. `zephyr.clear_avoid` removes them. Feature `plan_avoid`; see `docs/API.md`.
