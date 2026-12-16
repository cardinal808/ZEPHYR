### Planner efficiency: enough data before a new value counts

- The efficiency from a set meter over the last week now counts only when enough energy went through the battery in that week, and not when most of it is a change in charge level. Before, a meter with five days of data won even when the set was hardly used, so a new set could get a far too low efficiency and stop doing anything. With both a meter week and a history, they are weighted by their energy; an unlikely value from little data is not used.
- The efficiency the planner learns itself counts in full from three full cycles; before that it is mixed with the default, so a few hours of a new set no longer decide the plan.
- The sets view says per set which meter source the planner uses and why.
