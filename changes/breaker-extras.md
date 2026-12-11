### The sets' breaker: its own current sensors, and set by ZEPHYR Control

- Under *Circuit of the sets* you can give a current sensor (A) per phase of the sets' own breaker. What it measures that is not the sets (another consumer on the same breaker) lowers what the sets may charge on that phase, live. Together with a large consumer on the breaker, the larger of the two counts.
- `zephyr.register_load` gets `sets_breaker` (`L1`, `L2`, `L3`, `all` or `none`), so ZEPHYR Control can put its charge point on the sets' breaker.
