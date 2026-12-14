### AC solar on a Mix counts only when it holds in daylight

- A SolarFlow Mix counted as having an inverter on its PV-IN AC port after a single reading of 100 W, which can be a short peak when the set wakes up at night; that gave the "AC port closed" repair to sets with only DC panels. Now the AC solar must hold for three checks in a row (2 minutes) while the plan expects sun.
- A value kept by an earlier version is only trusted from 200 W; a lower one was probably such a peak. Setting the inverter choice to *Yes* or *No* still decides on its own.
