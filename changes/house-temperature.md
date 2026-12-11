### House on the outdoor temperature
- New setting *House on the outdoor temperature* (heating, cooling or both, with its own heating and cooling limit): for a heat pump or electric heating without its own meter. ZEPHYR learns from the house use per day how much more the house uses per degree day, and corrects the plan with the weather forecast: a cold day after a mild week gets more use.
- One line for all days with a base per day type, outliers removed, and only used when there is a clear relation (at least 10 days and enough difference in temperature). The extra use is spread over the day like it falls on cold days.
- Consumers with their own counter on the outdoor temperature are left out of the house use for it, so they are not counted twice.
- The settings view, the diagnostics and a reason note (`house_temperature`) show the line and the expected extra use.
