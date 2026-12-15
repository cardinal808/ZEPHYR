### Reservations: a battery limit per set, and the usable energy in the live view

- A reservation's battery limit per set now holds for every set: each set charges at most that from the grid, and the total is their sum. Before, it became one total that the sets shared as they liked, so one set could take more. New field `battery_max_charge_w_per_set` (W, no rounding through A); `battery_max_charge_a` is per set as well.
- The live view gives the usable battery energy (above the minimum, and after the losses of delivering), as `sensor.zephyr_energy_available` does.
