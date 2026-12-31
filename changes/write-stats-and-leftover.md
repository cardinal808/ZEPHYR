### Write counts no longer grow without the diagnostics, and a failed stop after a restart is tried again

- The counts of writes per set (the last 24 hours) are now trimmed on every write. Before, they were only trimmed when the diagnostics were opened, so an installation whose diagnostics nobody opened used a little more memory every day.
- After a restart in shadow mode, ZEPHYR stops a command the set still runs from before (0 W). If the set did not take that 0 W, ZEPHYR still said it had stopped. Now it tries again at the next check, and the notice only comes once the set has taken it.
- That log line names the set by its number, not its serial number.
