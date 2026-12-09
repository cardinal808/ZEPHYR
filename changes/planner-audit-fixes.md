### Planner: no negative end value, H0 pays the hold start, one refill formula

- With a negative buy price somewhere in the horizon, the energy left at the end got a negative value, so the plan could deliver in the very quarter where importing pays. The end value is now never below 0.
- *Hold, solar to the grid* (H0) now pays the same start cost as *Hold* when the plan leaves delivering or charging for it. Before, H0 was slightly favoured over H.
- The cost of refilling a kWh from the grid is one formula (`refill_cost`) for the buffer release and the explanation in *Why this plan*; the explanation counted the grid-charge threshold slightly differently.
