### API: `zephyr.get_consumers` lists the large consumers

- New service `zephyr.get_consumers` (feature `list_consumers`): every large consumer with its id, name, kind, meters, climate entity, the Home Assistant device of its counter, and whether `register_load` made it. Another integration can look here before it registers a load, and clean up loads it no longer knows. In `docs/API.md`.
