### Panel: the appliance estimate is kept for the running quarter

Chrome 159.0.8154.108 and .113 could still hang on the Plan tab with 0.8.674. Every message from Zephyr moved the panel clock, so the cost estimate on the appliance buttons was computed again each time: the cache was keyed on the exact millisecond. It is now keyed on the running quarter, and the appliance buttons get the clock to the minute, so they are not drawn again on every message.
