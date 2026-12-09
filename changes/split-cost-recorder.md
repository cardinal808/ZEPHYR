### Code: cost log split into parts
- `cost_recorder.py` (1,830 lines) is split without a change in behaviour: filling missed quarters (`cost_fill.py`), prices (`cost_prices.py`), own counters and corrections (`cost_corrections.py`) and reading, export and reports (`cost_reports.py`). Shared constants are in `cost_const.py`, and the declarations for the type checker are in `cost_recorder_base.py` (audit §4).
- No change in behaviour.
