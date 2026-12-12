### A write without an answer no longer looks like a second controller
- When a set does not answer a power command in time, it may still have carried it out. ZEPHYR now treats such a command as its own for 30 seconds and sends it once more after 2 seconds. A set that shows that value is no longer taken for another system, so ZEPHYR no longer drops to shadow mode after a single timeout (issue #585).
- A value ZEPHYR never sent still counts as before: twice within 5 minutes and ZEPHYR goes back to shadow mode.
- Diagnostics show per set how many writes got no answer and how often the set had carried one out anyway.
