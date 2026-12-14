### `zephyr.get_appliances` gives each appliance's entities and HA device

- Each appliance now has `switch_entity`, `power_entity`, `energy_entity` and `device_id` (each `null` when unknown), so ZEPHYR Control can take over planned appliances by itself. For a merged appliance the large consumer's entities fill the gaps. Fields only added; no new API version.
