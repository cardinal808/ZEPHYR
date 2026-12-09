### Small-power measurement: start time and one target per set

The small-power measurement now waits for the sets to start before it watches the house load: the settle time adds the longest learned start time of the sets (cold after standby, 0 W or a change of direction, else awake; the model's value until learned). A SolarFlow 800 Plus needs about 17 s to start, and that start no longer reads as a jump in the house load. A step lasts long enough to keep its settled part after the start.

With more sets, every set is asked the same power, so the target of a step is per set: the summary now has the numbers per set (`sets`), the total is compared with the target × the sets, and a step passes only when every set reaches its target. A set that stays at about 0 W is reported as "set N does not start at W W" (`not_started`) instead of as a deviation of the sum.
