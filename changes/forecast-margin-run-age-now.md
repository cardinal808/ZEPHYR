### Forecast prices: the larger margin for an old run only when no new forecast came in for a day

ZEPHYR takes a margin off forecast prices, the measured error of that day ahead, and made it 1.5 times larger for a run older than 24 hours. That age was counted up to the first forecast quarter instead of up to now. Once tomorrow's prices are known the forecast starts the day after tomorrow at midnight, so a run of a few minutes old already counted as old, and the second forecast day nearly always got the larger margin. The measured error already holds the distance in time, so the plan was too careful and charged less for an expensive day.

The age now counts up to now: the larger margin only applies when no new forecast came in for more than a day (after 36 hours the forecast is not used at all). The diagnostics show the age the margin used (`forecast_run_age_now_h`); the chart's run age still means the age at the first forecast quarter.
