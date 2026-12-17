### Curtailing: an inverter with a limit can have its on/off switch too

- Per inverter with a power limit you can now also choose an on/off switch and what it still gives at 0 % (its minimum). Many inverters still give 150–200 W at 0 %.
- At a negative price ZEPHYR first limits on the meter. With surplus left, it switches the inverters off one by one with their switch, the largest (the one that limits finely) last.
- An inverter goes on again only when the house takes more than its minimum (plus a margin), and not within 10 minutes of going off. After going on it gets 5 minutes to start up before the next decision. At most 6 switch changes an hour per inverter (an event `zephyr_inverter_switch_limit` above that).
- ZEPHYR remembers which switches it turned off itself, also over a restart. They go on at a positive price, when curtailing or switching off is turned off, in shadow mode and when ZEPHYR is unloaded or reloaded. A switch you turned off yourself is left alone.
