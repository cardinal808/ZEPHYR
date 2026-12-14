### A set that keeps passing power through is no longer left alone forever

- A set reporting bypass (`pass`) got no commands at all. With a device on the off-grid socket a SolarFlow 2400 AC can stay in that state and then never starts charging or delivering. Now, after 5 minutes of bypass without solar while ZEPHYR wants the set to work, ZEPHYR writes its command once, then waits 15 minutes before it tries again. Bypass with solar straight to the house stays the set's own business.
- The reason says what happens ("passing power through to the off-grid socket" or "passing solar to the house") instead of "no set", `zephyr/sets` gives `bypass_kind`, and the diagnostics count bypass per kind over 24 hours.
