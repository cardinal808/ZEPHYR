### Forecast errors per source as sensors and in the diagnostics

Per day of the last 90, ZEPHYR now works out how good each forecast was: each price forecast (jeroen.nl, DynTarNL, EpexPredictor, the ZEPHYR mixes) a day and two days ahead, the solar forecast and the use against the day-ahead plan. Yesterday's errors are sensors with a state class (`sensor.zephyr_forecast_error_*`; the price forecast in use, solar and use are on by default), and the days with the means over 30 and 90 days are in the diagnostics (`forecast_scores`). Error figures only.
