### Clean-up: the efficiency from the meter's history read once is gone

Since the planner takes the meter's rolling window (60 days, worked out every night), the older *efficiency from the history* (a background job, its result and *Use in the planner*) was no longer used. Its three websocket commands, its code and the optional SoC sensor of a set's meter (only that job read it) are removed. Saved settings and the window's start stay as they are.
