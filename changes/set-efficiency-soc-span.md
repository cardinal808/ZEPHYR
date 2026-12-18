### Efficiency (set) takes the change in storage over the hours its power sensor covers

The set's own efficiency compared the power sensor's hours with the SOC change over the whole week. When the power sensor covered only part of the week (it was off with one set, or the set's entities were gone in 0.8.671–0.8.674), the change in storage did not match and the efficiency stayed empty. It now uses the SOC at the start and end of the hours with power data.
