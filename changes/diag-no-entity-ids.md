### Diagnostics without entity ids

- Entity ids can be personal (a room or device name), and diagnostics are often posted in public issues. Every entity id in the diagnostics is now replaced by its domain, a number and the integration it comes from, for example `sensor#3 (homewizard)`. The same entity keeps the same number throughout the file, so relations stay visible. ZEPHYR's own entities stay as they are.
- The attribute `blocks` of a flexible load's target power is no longer written to the recorder (it changes with every plan).
- Tests: a reload hand-over could look expired after some test orders (the hand-over kept the real clock while the tests' clock was frozen). No change for users.
