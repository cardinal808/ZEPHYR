### Tariffs: core 0.14, the Budget Thuis solar bonus from 2027

- The tariff core is now version 0.14.0, with the table of 11-12-2026. The solar bonus of Budget Thuis from 1-1-2027 follows its conditions:
  - **Fixed hours per month** (for example January 09:00–17:00 and June 05:00–22:00) instead of sunrise to sunset.
  - **A cap per delivery year:** only the first 5,000 kWh of export in the 12 months from the start of your dynamic contract. Fill in *Contract start date* under Settings → Tariffs; until then a repair asks for it and ZEPHYR counts the bonus as if the cap has not been reached. ZEPHYR counts all export from the grid meter since the start of the current delivery year (not before 1-1-2027); once the cap is reached, the bonus is 0.
  - **No bonus on battery export:** the planner prices export from the battery without the bonus, so it never discharges into the bonus hours for the bonus (the conditions forbid it). Solar export keeps the bonus.
- The diagnostics show the cap, the day the counting starts and the kWh counted so far (not the contract date itself).
