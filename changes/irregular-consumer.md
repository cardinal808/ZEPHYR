### A charge point that charges now and then is no longer predicted

- A large consumer gets the setting *Irregular (do not predict)*: its use still counts live as not from the battery, but it is not learned into the expected use. The planner then only knows it from a reservation or another planner's plan (`zephyr.plan_flexible`). On by default for a charge point, off for the rest. When it changes, the learned profile is built again from the history.
- The learned use of the loads the battery does not feed is more robust: an hour is only expected when the load ran in at least half of the days of that kind, and then at its usual size. One night of charging in a week no longer makes the next nights look busy; an air conditioner every evening stays in.
- When the plan pauses grid charging because of that expected use, the plan notes say so (`paused_for_excluded`, with the kWh and the time).
