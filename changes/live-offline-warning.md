### Live with a set offline: allowed with one warning when other sets can run

- A set that is in use but offline no longer keeps the other sets from going live. ZEPHYR goes live and steers the sets that are there; the offline one joins again when it is back. When live starts this way, one notice says so (*Live without set n*); it goes away once the set is back.
- With only one set, or when every set in use is offline, live still waits.
- `zephyr/now` gives `live_warnings` next to `blockers`.
