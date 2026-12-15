### Temperature correction: energy counters in Wh are read right

- An energy counter in Wh (or MWh) is now read in kWh when the use against the outdoor temperature is learned, so a heat pump no longer seems to use thousands of kWh a day. The same for the set meters, and outdoor temperature statistics are read in °C.
- A line no single appliance can have (standby above 5 kW, more than 50 kWh per degree day, or a day above 200 kWh) is not used, with a repair message; an appliance learned with the wrong unit learns again from its statistics at the next start.
- The temperature correction of a day is now at most the expected use of that day, and the expected use of an hour never drops below the profile's lowest hour, so the plan no longer sees a day without any use.
