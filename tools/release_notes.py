"""Versions, titles and notes of releases from CHANGELOG.md.

Version numbers (from 2026.12.1):
- a **release** is ``<year>.<month>.<n>`` (``2026.12.1``), made only by the workflow *Promote
  release*; the number starts at 1 again in each month;
- a **beta** (pre-release) is the next release with ``b<n>``: ``2026.12.2b1``, ``2026.12.2b2``, …,
  made by the nightly workflow from the change notes of that day.

Older versions (``0.8.721``) were all releases.

``python3 tools/release_notes.py`` prints one JSON line per version: {"version", "title", "notes"}.
Used by sync-release-notes.yaml to bring existing releases in line with the CHANGELOG (#480), and
by the release workflows (``notes_for``).
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

VERSION = r"\d+\.\d+\.\d+(?:b\d+)?"
HEADING = re.compile(rf"^### ({VERSION})\b(.*)$", re.M)
SECTION_END = r"(?=^#{1,3} |\Z)"
"""A section runs to the next heading of level 1–3 (``####`` items of a beta stay inside it)."""


@dataclass(frozen=True)
class Version:
    year: int
    month: int
    number: int
    beta: int | None = None

    @classmethod
    def parse(cls, text: str) -> Version:
        m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:b(\d+))?", text.strip().removeprefix("v"))
        if m is None:
            raise ValueError(f"not a version: {text!r}")
        beta = int(m.group(4)) if m.group(4) else None
        return cls(int(m.group(1)), int(m.group(2)), int(m.group(3)), beta)

    @property
    def is_beta(self) -> bool:
        return self.beta is not None

    @property
    def release(self) -> Version:
        """The release this beta leads to (itself for a release)."""
        return Version(self.year, self.month, self.number)

    def __str__(self) -> str:
        return f"{self.year}.{self.month}.{self.number}" + (f"b{self.beta}" if self.beta is not None else "")


def next_release(last: Version, today: date) -> Version:
    """The release after ``last``: the next number in this month, else 1 in the new month (also
    after the old numbers such as 0.8.721)."""
    if (last.year, last.month) == (today.year, today.month):
        return Version(today.year, today.month, last.number + 1)
    return Version(today.year, today.month, 1)


def next_beta(current: Version, today: date) -> Version:
    """The beta after the version in manifest.json: the next ``b`` of the same release, or the
    first beta of the next release after a release."""
    if current.is_beta:
        return Version(current.year, current.month, current.number, (current.beta or 0) + 1)
    release = next_release(current, today)
    return Version(release.year, release.month, release.number, 1)


def section(text: str, version: str) -> str | None:
    """The body of ``### <version>`` (without its heading), or None."""
    m = re.search(rf"^### {re.escape(version)}\b.*?$(.*?){SECTION_END}", text, re.S | re.M)
    return m.group(1).strip() if m else None


def versions(text: str) -> list[str]:
    """The versions in the CHANGELOG, newest first."""
    return [m.group(1) for m in HEADING.finditer(text)]


def last_release(text: str) -> Version | None:
    """The newest release (no beta) in the CHANGELOG."""
    for v in versions(text):
        parsed = Version.parse(v)
        if not parsed.is_beta:
            return parsed
    return None


def betas_of(text: str, release: str) -> list[str]:
    """The betas that a release took together: the beta sections right below its heading, up to
    the release before it (newest first)."""
    found = versions(text)
    if release not in found:
        return []
    out = []
    for v in found[found.index(release) + 1 :]:
        if not Version.parse(v).is_beta:
            break
        out.append(v)
    return out


def notes_for(text: str, version: str) -> str:
    """The release notes of a version: a beta its own section; a release its own section followed
    by the sections of the betas it took together."""
    own = section(text, version)
    parts = [own] if own else []
    for beta in betas_of(text, version):
        body = section(text, beta)
        if body:
            parts.append(f"### {beta}\n{body}")
    return "\n\n".join(parts) if parts else f"Version {version}."


def sections(text: str) -> list[dict[str, str]]:
    out = []
    for m in HEADING.finditer(text):
        version = m.group(1)
        out.append({"version": version, "title": f"{version}{m.group(2)}".strip(), "notes": notes_for(text, version)})
    return out


def main(path: str = "CHANGELOG.md", version: str | None = None) -> None:
    text = Path(path).read_text(encoding="utf-8")
    if version:  # one version: its notes as plain text (the release workflows)
        sys.stdout.write(notes_for(text, version) + "\n")
        return
    for item in sections(text):
        sys.stdout.write(json.dumps(item, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
