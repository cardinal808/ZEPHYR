"""The change notes in changes/ (tools/apply_changes.py)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from datetime import date  # noqa: E402

from apply_changes import apply, check_language, dutch_share, parse, promote  # noqa: E402
from release_notes import Version, next_beta, next_release, notes_for, sections  # noqa: E402


def test_every_note_in_the_repository_is_valid() -> None:
    for path in (ROOT / "changes").glob("*.md"):
        if path.name.lower() != "readme.md":
            text = path.read_text(encoding="utf-8")
            parse(text)
            check_language(text)  # #480: English only


def test_a_dutch_note_is_refused_an_english_one_with_a_dutch_label_not() -> None:
    dutch = (
        "### Laden forceren\n- Nieuwe schakelaar: de planner laadt de accu tot 100 % op de goedkoopste kwartieren, "
        "ook als het niet loont.\n"
    )
    with pytest.raises(ValueError):
        check_language(dutch)
    english = (
        "### Force charging\n- New switch *Force charging* (*Laden forceren*): the planner fills the battery to 100 % "
        "on the cheapest quarters (`switch.zephyr_force_charge`, OPDRACHT-laden-forceren).\n"
    )
    check_language(english)
    assert dutch_share(english) == 0.0


def test_a_note_without_heading_or_with_a_version_is_refused() -> None:
    with pytest.raises(ValueError):
        parse("Just text\n- a line")
    with pytest.raises(ValueError):
        parse("### 0.8.300 — A title\n- a line")
    assert parse("### A title\n- a line\n") == ("A title", "- a line")


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "custom_components" / "zephyr").mkdir(parents=True)
    (tmp_path / "custom_components" / "zephyr" / "manifest.json").write_text('{\n  "domain": "zephyr",\n  "version": "0.8.245"\n}\n')
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## Unreleased\n\n### 0.8.245 — Old\n- old\n")
    (tmp_path / "changes").mkdir()
    return tmp_path


def _version(root: Path) -> str:
    return str(json.loads((root / "custom_components" / "zephyr" / "manifest.json").read_text())["version"])


DEC = date(2026, 12, 23)


def test_the_notes_of_a_day_become_one_beta(tmp_path: Path) -> None:
    """All notes of a nightly run: one beta of the next release (after 0.8.x: 2026.12.1b1)."""
    root = _repo(tmp_path)
    (root / "changes" / "a-first.md").write_text("### First change\n- one\n")
    (root / "changes" / "b-second.md").write_text("### Second change\n- two\n")
    (root / "changes" / "README.md").write_text("# not a note\n")
    assert apply(root, DEC) == "2026.12.1b1"
    assert _version(root) == "2026.12.1b1"
    log = (root / "CHANGELOG.md").read_text()
    assert log.index("### 2026.12.1b1") < log.index("#### First change") < log.index("#### Second change") < log.index("### 0.8.245")
    assert sorted(p.name for p in (root / "changes").iterdir()) == ["README.md"]
    assert apply(root, DEC) is None  # nothing left
    (root / "changes" / "c-third.md").write_text("### Third change\n- three\n")
    assert apply(root, DEC) == "2026.12.1b2"  # the next beta of the same release


def test_promote_makes_the_release_with_its_betas_as_notes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "changes" / "a.md").write_text("### First change\n- one\n")
    apply(root, DEC)
    (root / "changes" / "b.md").write_text("### Second change\n- two\n")
    apply(root, DEC)
    with pytest.raises(ValueError):
        promote(root, "2026.12.1b1", DEC)  # only the beta in manifest.json (the newest)
    assert promote(root, "2026.12.1b2", DEC) == "2026.12.1"
    assert _version(root) == "2026.12.1"
    log = (root / "CHANGELOG.md").read_text()
    assert log.index("### 2026.12.1\nRelease of 2026.12.1b1 to 2026.12.1b2.") < log.index("### 2026.12.1b2")
    notes = notes_for(log, "2026.12.1")
    assert "Release of 2026.12.1b1 to 2026.12.1b2." in notes
    assert (
        notes.index("### 2026.12.1b2")
        < notes.index("#### Second change")
        < notes.index("### 2026.12.1b1")
        < notes.index("#### First change")
    )
    assert "0.8.245" not in notes  # only the betas since the release before
    assert notes_for(log, "2026.12.1b1") == "#### First change\n- one"
    # After the release: the first beta of the next one; a new month starts at 1 again.
    (root / "changes" / "c.md").write_text("### Third change\n- three\n")
    assert apply(root, DEC) == "2026.12.2b1"
    assert promote(root, "2026.12.2b1", date(2027, 1, 4)) == "2027.1.1"
    (root / "changes" / "d.md").write_text("### Fourth change\n- four\n")
    assert apply(root, date(2027, 1, 5)) == "2027.1.2b1"
    titles = [s["version"] for s in sections((root / "CHANGELOG.md").read_text())]
    assert titles[:4] == ["2027.1.2b1", "2027.1.1", "2026.12.2b1", "2026.12.1"]


def test_version_numbers() -> None:
    assert next_release(Version.parse("0.8.721"), DEC) == Version(2026, 12, 1)
    assert next_release(Version.parse("2026.12.4"), DEC) == Version(2026, 12, 5)
    assert next_release(Version.parse("2026.12.4"), date(2027, 1, 2)) == Version(2027, 1, 1)
    assert str(next_beta(Version.parse("2026.12.4"), DEC)) == "2026.12.5b1"
    assert str(next_beta(Version.parse("2026.12.5b3"), DEC)) == "2026.12.5b4"
    assert Version.parse("v2026.12.5b3").is_beta and not Version.parse("2026.12.5").is_beta
    with pytest.raises(ValueError):
        Version.parse("2026.12")


def test_the_old_versions_keep_their_notes() -> None:
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    old = next(s for s in sections(log) if s["version"] == "0.8.721")
    assert old["title"].startswith("0.8.721 — ") and old["notes"] and "### " not in old["notes"]
