### Small-power test: redo a step after a jump in the house load
- A jump of more than 200 W in the house load (a dishwasher, a 3D-printer heatbed) no longer stops the whole test: the step is done again after the pause at 0 W, at most twice. Only then the test stops.
- A stopped test still proposes from the steps that passed ("from 60 W, lower not tested").
- The info text asks to run the test while the house load is steady, and the stop reason shows the jump (before → after W and when).
