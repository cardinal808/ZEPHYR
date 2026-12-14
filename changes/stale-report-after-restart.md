### A set that reports frozen values after a restart of HA is used again

- Seen after a restart of HA while a set was exporting: for about 15 minutes the set kept reporting the same 2 kW to the house while its packs gave nothing, together with a `pass` value. ZEPHYR took that as "the set handles this itself", sent it nothing and showed "no set available".
- A report that sends more to the house than the packs, solar and grid can give is now recognised as frozen: its power is taken from the packs, and a `pass` with it no longer blocks the set. Solar below 50 W no longer counts as "solar passing through" for these rules. Right after resuming, the first command with power is written even when the set reports `pass`.
- `zephyr/sets` gives `stale_power` per set; the diagnostics count frozen reports and the last `pass` values per set.
