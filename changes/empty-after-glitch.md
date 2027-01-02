### A full battery is no longer held "empty" after a wrong report of 0 %

A set that restarts (or updates) can report 0 % without its packs for a single read, then its real state of charge again. ZEPHYR took that 0 % as empty and started recharging; the next report said 100 %, the recharge stopped, and ZEPHYR then held the set "empty" for up to a day: the panel said *Empty* at 98 %, and the battery did not deliver.

- A report with 0 % and no packs (or with `dataReady` 0) now counts as a failed read, not as a state of charge. As before, a set only goes offline after three failed reads in a row.
- After a recharge, ZEPHYR holds the battery for at most the recharge target. A recharge that ends far above it no longer keeps the set "empty".
