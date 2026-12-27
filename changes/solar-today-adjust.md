### Option: adjust the solar forecast during the day

New option under the solar forecast: *Adjust the solar forecast during the day*. ZEPHYR compares today's production so far with the forecast for that time and plans the rest of today with that ratio, damped while little has been forecast yet (in full from 2 kWh) and limited to 0.5–1.5, so one cloud does not set the afternoon. Tomorrow starts from the forecast again; with the correction of the solar forecast on, this comes after it. Diagnostics show the factor under `solar.today`. Off by default.
