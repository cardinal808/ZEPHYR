### House picture: the choice *Battery types in the picture* is stored

- `zephyr/house/picture` takes `battery_types` (`auto`, `on`, `off`; default `auto`). It is stored with the other picture settings, so it holds on every device. Not sent: the stored value stays.
- Given back in `zephyr/settings/get` (`house_picture.battery_types`) and in `zephyr/stroom` (`battery_types`).
