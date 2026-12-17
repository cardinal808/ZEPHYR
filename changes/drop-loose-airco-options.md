### Airco 1's loose options are removed

- The counter and climate entity of the first air conditioner, and the shared list of blocked modes, were still stored as loose options next to the consumers list and kept equal in both directions. At the first start they move into the first consumer (a last change in them is taken over), and the loose options are removed. Nothing changes in what ZEPHYR does.
- The three hidden settings are gone from the settings schema, and so is their status line.
- Each air conditioner with a climate entity is kept off the battery in its own modes only; the shared list no longer adds to them.
