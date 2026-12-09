### Cost log: a counter may add only what is possible in a quarter
- A counter jump counted as energy up to 25 kWh per quarter, and over a gap up to 25 kWh for every quarter of the gap. So a solar counter that came back after a few hours could add 139 kWh to one day. Now:
  - a solar counter may add at most 1.5 × the highest quarter of the last 30 days, and over a gap only for the daylight quarters in it;
  - the grid counters may add at most what the main fuse can carry (main fuse × phases × 230 V × 0.25 h).
  A larger step is a jump: the quarter is filled as before, and the jump is noted in the diagnostics.
- The savings view lists days whose solar is more than 1.5 × the highest of the 30 days before (`suspect_solar_days`), for a notice in the panel.
