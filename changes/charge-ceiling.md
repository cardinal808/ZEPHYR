### A set's real charging maximum, learned

- Some sets charge from the grid at less than the maximum they report. Example: an 800 Plus with one battery reports 1000 W but charges at about 545 W, every time. ZEPHYR now learns this per set. It needs at least three charging shortfalls on at least two days, within 10 % of each other, with a cool inverter and no solar. Shortfalls near full, from heat or from one battery do not count.
- The planner plans with the learned value, so a cheap charging block is long enough to fill the battery. The distributor asks such a set at most 20 % above it, so the set can still show it can do more.
- The learned value is dropped when the batteries change, or when the set charges clearly above it (15 % or more for a minute) twice.
- A shortfall at about that maximum now has the cause "the set's own maximum" instead of "reason unknown" or "seems stuck", without a notification.
- In *Sets* and the diagnostics: `charge_ceiling` per set (the learned value and the shortfalls it is based on; no serial numbers).
