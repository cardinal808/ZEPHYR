### The "Zero on the meter" score of the day survives a restart and a reload
- After an update or restart the card *Zero on the meter today* could start over (issue #597): the stored day was skipped when the controller had already taken a step or two before it was read. It is now added to what was collected since the start, once.
- A reload takes the day's score along, and the score and the month peaks are saved when ZEPHYR stops.
