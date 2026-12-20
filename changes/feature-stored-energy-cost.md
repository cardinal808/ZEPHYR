### The Battery card shows what the charge in the battery cost
OPDRACHT-stored-energy-cost (user request: show the cost of the charged kWh next to the state of charge).
- The *Battery* card (*Accu*) on the panel's home screen shows, under the state of charge, what the energy in the battery cost in total and its average price per kWh, for example *Charge € 1.23 · average 18.4 ct/kWh*. When ZEPHYR knows the origin of only part of the charge (installed on a charged battery), the line says over how many kWh.
- New sensors `sensor.zephyr_stored_energy_cost` (€) and `sensor.zephyr_stored_energy_price` (€/kWh), with the split into solar and grid as attributes.
- The figures come from the cost log, which already kept them: energy from the grid counts at the all-in price of its quarter, solar surplus at the export price given up. Delivering takes off a proportional share, so the average stays; losses make the rest dearer per kWh. Updated every quarter.
