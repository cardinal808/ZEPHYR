### Battery screen data: the days behind a set's own efficiency, and the sets' figure together

`zephyr/battery_days` now gives per set `efficiency_days` (the days its own power sensor counted) and for the week `efficiency_sets`: the sets' own figures together, weighted by what went in, over the sets with at least 5 days (`efficiency_sets_n`). A set whose power sensor had gaps no longer shows a figure from a few days as if it were the week; the panel can use these to show the same measure per set and together.
