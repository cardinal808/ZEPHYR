### Off-grid socket per set as a switch, for use in automations

- A set with an off-grid socket gets a switch *Off-grid socket* (`switch.zephyr_set_<n>_off_grid_socket`), for example for a fan on the inverter temperature. It shows what the set reports (eco counts as on, attribute `mode`) and switches the same way as the panel: only live, checked after 15 seconds and sent once more if needed. The README has an example automation.
- Switching counts towards the set's flash limit. Above it, in shadow mode, or when the set does not take the command, the action gives an error in your language instead of doing nothing.
- Switching to the state the socket already has writes nothing; turning on a socket in eco no longer turns it to normal (also from the panel).
