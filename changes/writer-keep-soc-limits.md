### Live: SOC limits are no longer lost behind a power command

- When ZEPHYR wrote new SOC limits (at the start, a settings change, calibration or *Force charging*) and in the same step a power command for the same set, the power command replaced the limits before they were sent. The set kept its old limits, and ZEPHYR did not try again. Now a waiting setting (SOC limits, `gridReverse`) is never replaced: it is written first, the power command right after it. A newer power command still replaces an older one that is waiting.
- SOC limits the set does not report within 2 minutes (a failed write, a set that did not take them) are written again, at most 3 times in a row, then once an hour, within the flash limit.
