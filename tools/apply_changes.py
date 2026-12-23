"""Turn the change notes in ``changes/`` into a beta, and a beta into a release.

A pull request does not touch ``manifest.json`` or ``CHANGELOG.md``: it adds one file
``changes/<branch>.md`` whose first line is ``### <title>`` (no version number) and whose rest
is the text for the CHANGELOG. Two pull requests can then never conflict on the version or the
CHANGELOG.

- **Beta** (``apply``, the nightly workflow *Release*): all notes of the day become one beta
  (``2026.12.2b1``, then ``b2``, …; see ``release_notes``): one section ``### <beta>`` at the top
  of the CHANGELOG with a ``#### <title>`` per note, the version in ``manifest.json``, the notes
  removed.
- **Release** (``promote``, the workflow *Promote release*): the newest beta becomes the next
  release (``2026.12.2``): a section ``### <release>`` above its betas, the version in
  ``manifest.json``. Its release notes are its betas together (``release_notes.notes_for``).

Usage:
- ``python3 tools/apply_changes.py [repo root]``: the beta; prints its version, or nothing;
- ``python3 tools/apply_changes.py --promote <beta> [repo root]``: prints the release version;
- ``python3 tools/apply_changes.py --check <note> …``: the pull-request check.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_notes import Version, betas_of, last_release, next_beta, next_release

HEADING = re.compile(r"^### (?P<title>.+)$")
VERSION_IN_TITLE = re.compile(r"^\d+\.\d+\.\d+\b")
UNRELEASED = "## Unreleased\n\n"


def notes(root: Path) -> list[Path]:
    """The change notes, oldest first (when git added them; else by name)."""
    files = [p for p in sorted((root / "changes").glob("*.md")) if p.name.lower() != "readme.md"]

    def added(p: Path) -> int:
        try:
            out = subprocess.run(
                ["git", "log", "--diff-filter=A", "--format=%ct", "--", str(p.relative_to(root))],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            ).stdout.split()
            return int(out[-1]) if out else 0
        except (OSError, ValueError):
            return 0

    return sorted(files, key=lambda p: (added(p), p.name))


def parse(text: str) -> tuple[str, str]:
    """(title, body) of a note; ValueError when the first line is not ``### <title>``."""
    lines = text.strip("\n").splitlines()
    match = HEADING.match(lines[0]) if lines else None
    if match is None:
        raise ValueError("the first line must be '### <title>'")
    title = match.group("title").strip()
    if VERSION_IN_TITLE.match(title):
        raise ValueError("no version number in the title: the workflow adds it")
    return title, "\n".join(lines[1:]).strip("\n")


DUTCH_WORDS = frozenset(
    [
        "de",
        "het",
        "een",
        "niet",
        "wordt",
        "worden",
        "staat",
        "nu",
        "bij",
        "voor",
        "van",
        "met",
        "ook",
        "alleen",
        "en",
        "op",
        "dat",
        "naar",
        "als",
        "er",
        "zijn",
        "aan",
        "om",
        "te",
        "wel",
        "dan",
        "nog",
        "geen",
        "maar",
        "uit",
        "kan",
        "deze",
        "wat",
        "of",
        "mag",
        "moet",
        "hun",
        "zich",
        "onder",
        "tot",
    ]
)
"""Common Dutch words that hardly occur in English (#480: notes are in English)."""
DUTCH_SHARE_MAX = 0.08
_SKIP = re.compile(r"`[^`]*`|\(\*[^*]*\*\)|https?://\S+|\b[A-Z]+-[\w-]+")
"""Left out of the count: code in backticks, a Dutch label in brackets as (*Laden forceren*), links
and document names such as OPDRACHT-…."""


def dutch_share(text: str) -> float:
    """The share of common Dutch words in a note (0–1)."""
    words = re.findall(r"[a-zA-ZÀ-ÿ]+", _SKIP.sub(" ", text).lower())
    if not words:
        return 0.0
    return sum(1 for w in words if w in DUTCH_WORDS) / len(words)


def check_language(text: str) -> None:
    """ValueError when a note reads as Dutch: notes and release texts are English only (#480)."""
    share = dutch_share(text)
    if share > DUTCH_SHARE_MAX:
        raise ValueError(f"the note reads as Dutch ({share:.0%} common Dutch words): write it in English (changes/README.md)")


MANIFEST_VERSION = re.compile(r'"version": "[0-9.b]+"')


def today_here() -> date:
    """Today in the Netherlands (the nightly run is at 03:00 local time)."""
    return datetime.now(ZoneInfo("Europe/Amsterdam")).date()


def _read(root: Path) -> tuple[Path, str, Path, str]:
    manifest_path = root / "custom_components" / "zephyr" / "manifest.json"
    changelog_path = root / "CHANGELOG.md"
    changelog = changelog_path.read_text(encoding="utf-8")
    if UNRELEASED not in changelog:
        raise ValueError("CHANGELOG.md has no '## Unreleased' section")
    return manifest_path, manifest_path.read_text(encoding="utf-8"), changelog_path, changelog


def _write(manifest_path: Path, manifest_text: str, version: str, changelog_path: Path, changelog: str) -> None:
    manifest_path.write_text(MANIFEST_VERSION.sub(f'"version": "{version}"', manifest_text, count=1), encoding="utf-8")
    changelog_path.write_text(changelog, encoding="utf-8")


def apply(root: Path, today: date | None = None) -> str | None:
    """All change notes become one beta; None when there are none."""
    files = notes(root)
    if not files:
        return None
    manifest_path, manifest_text, changelog_path, changelog = _read(root)
    beta = next_beta(Version.parse(json.loads(manifest_text)["version"]), today or today_here())
    items = []
    for path in files:
        title, body = parse(path.read_text(encoding="utf-8"))
        items.append(f"#### {title}\n" + (f"{body}\n" if body else ""))
    section = f"### {beta}\n" + "\n".join(items) + "\n"
    changelog = changelog.replace(UNRELEASED, UNRELEASED + section, 1)
    for path in files:
        path.unlink()
    _write(manifest_path, manifest_text, str(beta), changelog_path, changelog)
    return str(beta)


def promote(root: Path, beta: str, today: date | None = None) -> str:
    """The beta in manifest.json becomes the next release; returns its version."""
    manifest_path, manifest_text, changelog_path, changelog = _read(root)
    current = json.loads(manifest_text)["version"]
    if current != beta or not Version.parse(beta).is_beta:
        raise ValueError(f"{beta} is not the beta in manifest.json ({current})")
    last = last_release(changelog)
    release = next_release(last, today or today_here()) if last else Version.parse(beta).release
    head = f"### {release}\n"
    changelog = changelog.replace(UNRELEASED, UNRELEASED + head + "\n", 1)
    taken = betas_of(changelog, str(release))
    first = taken[-1] if taken else beta
    line = f"Release of {beta}." if first == beta else f"Release of {first} to {beta}."
    changelog = changelog.replace(UNRELEASED + head + "\n", UNRELEASED + head + line + "\n\n", 1)
    _write(manifest_path, manifest_text, str(release), changelog_path, changelog)
    return str(release)


def check(paths: list[str]) -> int:
    """``--check <note> …``: the pull-request check (a valid heading, English). Returns the exit code."""
    failed = 0
    for name in paths:
        try:
            text = Path(name).read_text(encoding="utf-8")
            parse(text)
            check_language(text)
        except (ValueError, OSError) as err:
            print(f"::error file={name}::{err}")
            failed = 1
    return failed


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        sys.exit(check(sys.argv[2:]))
    if len(sys.argv) > 2 and sys.argv[1] == "--promote":
        print(promote(Path(sys.argv[3] if len(sys.argv) > 3 else ".").resolve(), sys.argv[2]))
        sys.exit(0)
    new = apply(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve())
    if new:
        print(new)
