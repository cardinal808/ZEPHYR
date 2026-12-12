### Consumers: merge an appliance and a large consumer on the same meter

- `zephyr/consumers` marks an appliance and a large consumer that measure the same thing (`duplicate`: the other's id and name).
- New `zephyr/consumers/merge`: the large consumer goes into the appliance. It becomes one consumer per run with the large consumer's choices (not from the battery, forecast, breaker); both keep what they learned, and it is still counted once. Changing those choices on the appliance stores them on the large consumer; removing it removes both.
