### Solar forecast: Helios Forecast is read, an unreadable sensor falls back, and no solar at night

- A forecast sensor of Helios Forecast is read (its `forecast` attribute), next to Solcast.
- When the chosen forecast sensor cannot be read, ZEPHYR uses the forecast that its integration gives Home Assistant, else the one of the Energy dashboard, instead of yesterday's solar. A repair says which one.
- An inverter showing a few watts at night (below 15 W) no longer counts as solar.
