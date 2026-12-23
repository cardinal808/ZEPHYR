### ZEPHYR keeps when the mode last changed

The now view has `mode_since`: when the mode last changed (from the mode select, the panel, a service or a fast mode that ends). Choosing the same mode again does not change it, and it is kept over a restart. Unknown (never changed since this update) is `null`. The panel can use it to hide the plan's mode note after 48 hours.
