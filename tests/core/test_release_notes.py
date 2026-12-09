"""tools/release_notes.py: the same title and notes as release.yaml takes from the CHANGELOG."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("release_notes", ROOT / "tools/release_notes.py")
assert spec is not None and spec.loader is not None
release_notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_notes)

TEXT = """# Changelog

## Unreleased

### 0.8.2 — Second
- B.

### 0.8.1 — First
- A.
  more

### 0.8.0
- Start.

## Older
"""


def test_title_and_notes_per_version() -> None:
    items = release_notes.sections(TEXT)
    assert [i["version"] for i in items] == ["0.8.2", "0.8.1", "0.8.0"]
    assert items[0] == {"version": "0.8.2", "title": "0.8.2 — Second", "notes": "- B."}
    assert items[1]["notes"] == "- A.\n  more"
    assert items[2]["title"] == "0.8.0"


def test_the_real_changelog_parses() -> None:
    items = release_notes.sections((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert len(items) > 400 and all(i["notes"] for i in items)
