### The weather forecast is chosen in the consumers list; the old air-conditioner list is gone

- **Settings → Consumers** now has the choice of the weather forecast (*Automatic* or a weather entity) under the list, when a consumer follows the outdoor temperature. Before, it could only be set in the old air-conditioner list, which the panel no longer showed.
- The old list editor of *Large consumers* and its command `zephyr/aircos/update` are removed. The panel only showed that list for a backend of before the consumers list; the panel and the backend always come together. New command `zephyr/consumers/weather`; `zephyr/consumers` also gives `weather` (`chosen`, `used`).
