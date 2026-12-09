### Code: planner runner split into parts
- `planner_runner.py` (1,430 lines) is split without a change in behaviour: the inputs of a plan (`planner_inputs.py`), learning from the cost log and the recorder (`planner_learning.py`) and the diagnostics (`planner_diag.py`). Shared helpers are in `planner_const.py`, and the declarations for the type checker are in `planner_runner_base.py` (audit §4).
- No change in behaviour.
