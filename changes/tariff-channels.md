### Tariff table: betas read their own channel; "update ZEPHYR" only when there is an update
- Betas read the tariff table of the beta channel (`/v2/next/`), with the newest calculation core, and fall back on the stable channel when it is not reachable. Releases keep reading the stable one, which never asks a newer core than the last stable ZEPHYR. Back from a beta to a release, a stored beta table is not used.
- The notice *The tariff table asks for a newer ZEPHYR* only appears when Home Assistant offers a newer ZEPHYR to update to. Otherwise ZEPHYR keeps calculating with the last table that fits and only writes a warning in the log, once a day.
- The diagnostics show the channel and where the table came from.
