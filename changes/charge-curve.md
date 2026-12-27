### The planner charges with each set's own power and a slower last part

The planner saw the sets as one battery charging at their total power up to full. With sets of different power, the fast ones were full first and only the slow ones still charged, and every set takes less near full, so a charge block could end before the slow sets were full. The planner now uses a charge curve: each set at its own maximum within its own limits, a full set dropping out, and above 95 % each set's power running down to 15 % of it at 100 %. A charge block starts earlier or lasts longer where needed.
