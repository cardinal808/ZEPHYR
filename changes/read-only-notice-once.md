### No repair after every restart for the Zendure integration that only reads

- Live next to the Zendure integration with *Operation* on *Off* is information, not a problem: the repair is gone. Instead there is one HA notification per set the first time ZEPHYR is live next to it (remembered over restarts), and the set view gets `read_only_elsewhere` for the panel.
- The repair for a set that another integration controls no longer disappears at a restart or while ZEPHYR starts. It goes only once that cause is gone, so HA keeps it ignored if you chose *Ignore*. The same holds for the repairs about foreign entities and the price source.
- When ZEPHYR is removed, its repairs go too.
