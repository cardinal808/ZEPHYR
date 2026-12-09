### Live: a stop of Home Assistant during grid charging or export sends 0 W

- When Home Assistant stops without a restart while the sets charge from the grid or export at a fixed power (plan charging or export, fast charge or discharge, recharging below the minimum), ZEPHYR now sets them to 0 W in RAM. Before, they ran on until full or empty, also in dear quarters, for as long as Home Assistant stayed off.
- A restart keeps the last command, as before. Delivering to the house also keeps its command at a stop: 0 W would draw the house from the grid.
