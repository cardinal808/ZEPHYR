### Feedback on a plan of another planner: grid limit conflicts

- For a load with fixed blocks (EVCC, the car's app), ZEPHYR now says where that plan and the house together go over the grid limit: the main fuse, the maximum import or the peak target. This comes as the event `zephyr_plan_feedback` when it changes, with an empty list once the conflicts are gone, and in `get_plan`. New feature `plan_feedback`.
- ZEPHYR does not change the blocks; it only reports.
