### Price difference in cents, with the break-even

- The plan view gets `spread` per day (today, tomorrow): the mean of the `n` dearest minus the `n` cheapest quarters of the day on all-in prices, where `n` is the quarters the battery needs to charge its usable energy (at least 4). Beside it is the difference from which grid charging pays with your own efficiency, wear and grid charging cost, whether the day reaches it, and the difference as a percentage of the bare market price.
- It covers the whole local day and only known prices: tomorrow stays empty until its prices are known. It is in the diagnostics too (`planner.spread`).
