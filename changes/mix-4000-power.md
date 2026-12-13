### SolarFlow 4000 Mix: up to its own 4000 W, and no PV-IN AC notice without an inverter there

- A set charges and delivers up to the lower of what it reports and its model's maximum, no longer capped at 2400 W. A 4000 Mix now goes up to 4000 W (within the circuit of the sets). Only a set of an unknown model that reports nothing stays at 2400 W.
- The notice *PV-IN AC port closed* and the trial *let the AC solar through* now only apply to a Mix with an inverter on that port: once AC solar of 100 W or more was seen (kept over a restart), or when the user says so. New per-set choice `ac_pv_inverter` (automatic / yes / no) in `zephyr/sets/update`; `zephyr/sets` gives it and `ac_pv_inverter_found`.
