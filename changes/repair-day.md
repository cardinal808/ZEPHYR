### Repair a day of the cost log

- New action `zephyr.repair_day` (`date`, `counters`: solar, grid or all, `mode`: statistics or estimate) and a card in *Savings*: rebuild the counter values of one day and calculate the savings again from that day. Always with a confirmation in the panel.
- `statistics`: the quarters come from Home Assistant's long-term statistics of the counters (5-minute rows, else the hour spread over its quarters); a quarter above the counter's limit counts as a jump and gets its neighbours. `estimate` (solar only): the same quarters of the days around it.
- A day whose solar is far above the 30 days before shows a notice in *Savings* with the button to calculate it again.
- The solar forecast check uses the repaired hours; after an estimate the day no longer counts.
- Diagnostics: `costs.repairs` lists each repair with the totals before and after.
