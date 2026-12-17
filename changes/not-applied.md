### A set that does not carry out a command is no longer a second controller

- When a set accepted ZEPHYR's command but kept exactly its old values and did nothing, ZEPHYR took that for a second controller and went to shadow mode, for example for a whole night of planned charging. Another controller would set other values, so this is now handled as a set that does not respond: ZEPHYR sends the command once more; with more sets it leaves that set out for a while (like a failed start) and the others take over. ZEPHYR stays live.
- A repair says *Set N does not carry out the command*; it goes as soon as the set carries out a command again. The log has `not_applied` events (sent and reported acMode) to see how often this happens.
- A set that runs with power at its old values still counts as driven by something else.
