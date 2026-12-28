### An inverter on the off-grid socket of a 2400 AC+ counts as solar, and passes when full

What comes in through the off-grid socket (an inverter on it, `gridOffPower` negative) now counts as solar at that set, like its own DC solar: in *Now*, *Power*, *Savings* and the planner, not as house use. No standby while it feeds in. With the trial *Pass AC solar through* on (now also for this case), a full battery delivers at least what that inverter gave in the last minutes (150 W to get it going), so the solar is not lost.
