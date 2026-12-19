### Planning an appliance again can replace its plan instead of adding runs

`zephyr.plan_appliance` adds runs. When ZEPHYR Control changed a plan, the new runs came on top of the old ones (9 washes and 2 dryers after a few changes), and every run costs many full plans. The new option `replace` (feature `appliance_replace`) replaces the runs of that appliance that have not started yet, and the dryer runs planned along with a washer. As a safety net, at most 5 runs of one appliance wait in the plan; beyond that the oldest is dropped. The plan button still adds one run per press.
