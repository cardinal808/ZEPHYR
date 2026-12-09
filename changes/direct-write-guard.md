### Live: direct writes stay within the flash limit and are counted once written

- Writes outside the normal control (own-use measurement, small-power measurement, the write test, the off-grid socket, leaving live, a leftover command after a restart) now go through one helper. A standby past the flash limit becomes 0 W in RAM, as in normal control; another flash write past the limit is not sent.
- A write counts only once the set accepted it. The standby at the end of the own-use measurement is now counted too. A failed or refused write is logged as a warning and in the decision log (`write_failed`, `flash_limit`).
