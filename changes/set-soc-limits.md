### Sets: own minimum and maximum charge level per set, and a set not in use

- A set can now have its own maximum charge level besides its own minimum. ZEPHYR stops charging that set there, counts it as full there, and the plan counts each set with its own range.
- The own limits are now written to the set itself. When the set cannot take an own limit (its firmware knows 0–50 % and 70–100 %), the nearest allowed value is written and ZEPHYR keeps the own limit itself.
- The sets view and the diagnostics show what ZEPHYR keeps per set and what is written to the set.
- A set not in use gets 0 W once and is then left alone (the Zendure app may drive it), without a second-controller warning; in use again, it is steered straight away.
