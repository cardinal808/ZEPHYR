### Workflow to bring existing release notes in line with the CHANGELOG
- New workflow *Sync release notes*, started by hand under Actions. It gives every existing GitHub release the title and notes of its CHANGELOG section, the same rule as a new release. Only releases that differ are edited, and by default it only lists them (dry run). Used once now for the translated entries (#480).
- No change in the integration.
