### Two small fixes for large consumers
- The power factor of a current meter is no longer learned from a counter step in which the air conditioner started or stopped: part of that step's kWh fell outside the measured current.
- ZEPHYR Control registering a counter that is one of the extra counters of a consumer the user made gets that consumer, instead of a second one on the same counter.
