### A sensor with the AC solar of a SolarFlow Mix

For a set with a PV-IN AC port (SolarFlow Mix), a new sensor *AC solar power (estimated)* shows the power of the inverter on that port. The set does not measure it: ZEPHYR works it out from the set's balance (what goes out and into the packs minus what comes from the grid and the packs), as it already did for the control, the panel and the diagnostics. *Solar power* stays the set's own DC solar, so with only an inverter on the AC port it stays at 0 W. Sets without the port get no such sensor.
