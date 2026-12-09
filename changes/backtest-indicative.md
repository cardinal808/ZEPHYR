### Backtest: how to treat tomorrow's unknown prices
- `tools/backtest.py --indicative copy|half|none`: before 13:00 the planner sees today's pattern as tomorrow (`copy`, as now), that pattern with half its spread (`half`), or no tomorrow at all (`none`). To decide whether indicative prices should steer the plan (audit #12). No change in the integration.
