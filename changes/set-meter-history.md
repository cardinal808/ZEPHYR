### An own AC meter per set (step 3: efficiency from the history)

- *Efficiency from history* reads the last 90 days of the meter's counters from Home Assistant's statistics and works out the round-trip efficiency at the socket. Periods with the same SoC at both ends count, with their spread and the result per month. Without a SoC, the whole history is used as an approximation. The stand-by of the set comes out too. The SoC comes from the set's own sensor, or from a SoC sensor chosen at the meter.
- The result is shown first. The planner uses it only after *Use in the planner*, and then also takes the stand-by as the set's own use, with the stand-by taken out of the efficiency.
- `zephyr/sets` shows per set the result (`meter_history`) and the efficiency the planner uses now (`planner_efficiency`). The result is kept over a restart.
