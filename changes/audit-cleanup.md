### Clean-up from the code audit

- The cost log closes one quarter at a time and never closes a quarter twice, also when filling a long gap takes longer than a quarter.
- Dead code removed; the 20 W limit tolerance and the 22 °C cooling limit are named constants used everywhere.
- A test keeps the reason codes, their log texts, the Home Assistant translations and the panel texts in step.
- CI pins the Home Assistant test package (`requirements_test_ha.txt`).
- No change in behaviour.
