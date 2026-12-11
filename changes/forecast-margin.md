### A forecast price no longer pushes aside a known gain

- With the price forecast counted in the plan, a forecast quarter now carries how much its price may be off: the measured mean error of that day ahead for the source in use (5 ct without measurements yet), × 1.5 for a run older than 24 hours, with VAT. In the choice only, delivering in such a quarter is worth that much less and grid charging there costs that much more. So the plan only keeps the battery full for tomorrow's forecast when it beats today's known peak by more than the forecast's error. The costs shown do not change.
- When the plan still holds charge for a forecast price, the plan notes say so (`hold_for_forecast`): the forecast price, its margin and the known price it leaves.
- Diagnostics: the margin per day in `planner.settings.forecast_margins`.
