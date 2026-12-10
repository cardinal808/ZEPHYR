### Force charging fills up within the known prices

- With *Force charging* on, the plan now fills the battery on the cheapest quarters of the known prices, not on a cheaper quarter of the price forecast a day later. If the known quarters are too few, it fills what it can there and the rest later.
- Diagnostics: `planner.settings` shows `force_charge`, `calibration_penalty` and `calibration_by` of the last plan run.
- The plan view has `force_charge_at`, the first planned charging quarter while forced. Without one, a `force_charge_none` note says why (`full` or `not_planned`).
