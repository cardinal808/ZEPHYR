### The highest power of a large consumer, for a reservation

- For each large consumer with a power meter, ZEPHYR looks up once a day the highest power of the last 30 days (from Home Assistant's statistics). The panel uses it as the default power of a reservation and shows it next to the field (`max_power_w` in the list of consumers).
