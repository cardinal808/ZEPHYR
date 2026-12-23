### A supplier integration is listed by its electricity price, not its first sensor

Settings > Sources > Prices listed each supplier integration (Frank Energie, Tibber, ...) by the first sensor it registered. For Frank Energie that was the price resolution, a setting without prices. ZEPHYR now picks the integration's sensor with the electricity price of now (a number per kWh, not gas, not a lowest/highest/average). An integration without such a sensor is still listed, with the reason, but cannot be chosen.
