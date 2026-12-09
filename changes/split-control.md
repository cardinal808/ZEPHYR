### Code: control split into parts
- `control.py` (2,600 lines) is split into parts without a change in behaviour: the leftover command after a restart, the off-grid socket, the live history, the measurements and direct writes, and the checks while live each have their own module (`control_*.py`). Shared constants are in `control_const.py`, and the declarations the parts share for the type checker are in `control_base.py` (audit §4).
- No change in behaviour.
