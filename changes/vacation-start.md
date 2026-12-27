### Vacation: a planned start

New entity `datetime.zephyr_vacation_from`: the start of a planned vacation. At that moment the vacation switches on by itself; until then the planner already plans the time from the start (up to the end in `datetime.zephyr_vacation_until`, if set) with the use while away, so it does not charge for days nobody is home. Switching the vacation on by hand, or clearing the start, cancels the plan; an end before a new start is dropped.
