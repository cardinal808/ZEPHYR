### The buffer is refilled within the known prices

- A buffer below its level is now refilled on the cheapest quarter of the known prices, not on a cheaper quarter of the price forecast. It is a safety stock, and a forecast can be wrong: on 10-12 the forecast for the next night was about €0.10 too low, and the buffer stayed short for a day for nothing.
- Without a price forecast and without indicative prices nothing changes.
- Diagnostics: `planner.settings.buffer_by`, the number of known quarters.
