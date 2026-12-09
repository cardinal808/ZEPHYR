"""Title and notes of a release from CHANGELOG.md, the same rule as release.yaml.

``python3 tools/release_notes.py`` prints one JSON line per version: {"version", "title", "notes"}.
Used by sync-release-notes.yaml to bring existing releases in line with the CHANGELOG (#480).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HEADING = re.compile(r"^### (\d+\.\d+\.\d+)\b(.*)$", re.M)


def sections(text: str) -> list[dict[str, str]]:
    out = []
    for m in HEADING.finditer(text):
        version = m.group(1)
        body = re.search(rf"^### {re.escape(version)}\b.*?$(.*?)(?=^##)", text, re.S | re.M)
        notes = body.group(1).strip() if body else f"Version {version}."
        out.append({"version": version, "title": f"{version}{m.group(2)}".strip(), "notes": notes})
    return out


def main(path: str = "CHANGELOG.md") -> None:
    for item in sections(Path(path).read_text(encoding="utf-8")):
        sys.stdout.write(json.dumps(item, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
