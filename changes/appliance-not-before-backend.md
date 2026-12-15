### Appliances: *not before* with *ready by* (backend)

- `zephyr/consumers/update` and `zephyr/consumers` carry `time_from` for an appliance with *ready by*; the run's window then starts at that time (or now, when later) and may cross midnight.
