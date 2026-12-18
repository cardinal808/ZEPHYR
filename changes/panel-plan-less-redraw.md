### Panel: the plan chart no longer redraws on every message

The Plan tab still hung in Chrome 159.0.8154.108 with the appliance buttons in their own card. The chart got a new list of planned appliance runs on every message from Zephyr and drew itself again each time; the list now stays the same until the appliances change. The cost estimate on the appliance buttons is kept until the plan, the appliance or the clock changes. Two extra test switches for `?zephyr_off=`: `runs` and `estimate`.
