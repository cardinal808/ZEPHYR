# Change notes

A pull request does **not** change `custom_components/zephyr/manifest.json` (the version) or `CHANGELOG.md`. It adds one file here instead, named after its branch:

```
changes/<branch>.md
```

```markdown
### Short title of the change
OPDRACHT-… (what it comes from).
- What changed, as it would stand in the CHANGELOG.
```

The first line is `### ` plus the title, **without** a version number. After the merge to `main` the note waits until the night: the workflow *Release (nightly beta)* (`tools/apply_changes.py`) turns all notes of that day into one beta (`2026.12.2b1`, `b2`, …): one CHANGELOG section with a `#### <title>` per note, the version in `manifest.json`, the notes removed, and a pre-release. The workflow *Promote release* makes the newest beta a release (`2026.12.2`), with the notes of all its betas. So two open pull requests never conflict on the version or the CHANGELOG, and nobody has to claim a number.

**Notes are in English (title and text).** UI names in *italics* as they appear in the English panel; add the Dutch label in brackets only when it helps, as (*Laden forceren*). The pull-request check refuses a note with too many common Dutch words (more than 8 %, code in backticks and such Dutch labels left out). Older CHANGELOG entries stay as they are.

The tests check every note here (`tests/core/test_changes.py`); the pull-request check fails when a pull request changes the version in `manifest.json` or edits `CHANGELOG.md`.
