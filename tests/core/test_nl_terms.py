"""The Dutch Home Assistant texts follow the word list (docs/woordenlijst-nl.md).

The panel has the same check in frontend/test/nl-terms.test.ts. This one covers
translations/nl.json (repairs, entities, options, exceptions) and the Dutch
reason texts of the engine.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

from custom_components.zephyr.core.engine import REASON_TEXT

ROOT = Path(__file__).resolve().parents[2]
WORD_LIST = ROOT / "docs" / "woordenlijst-nl.md"
HA_NL = ROOT / "custom_components" / "zephyr" / "translations" / "nl.json"
PLACEHOLDER = re.compile(r"\{[^}]*\}")


def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    out = []
    for line in WORD_LIST.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ") or line.startswith(("| Term", "|---")):
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line[2:-2])]
        found = re.fullmatch(r"`(.+)`", cells[2]) if len(cells) > 2 else None
        if found:
            out.append((cells[0], re.compile(found.group(1), re.M)))
    return out


def _texts(node: object, key: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(node, str):
        yield key, PLACEHOLDER.sub("", node)
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _texts(v, f"{key}.{k}" if key else k)


def _bad(texts: list[tuple[str, str]]) -> list[str]:
    return [f"{key}: {text[:80]!r} → {term}" for term, pattern in _patterns() for key, text in texts if pattern.search(text)]


def test_the_word_list_is_read() -> None:
    assert len(_patterns()) > 20


def test_the_home_assistant_texts_use_none_of_the_words_to_avoid() -> None:
    assert _bad(list(_texts(json.loads(HA_NL.read_text(encoding="utf-8"))))) == []


def test_the_reason_texts_use_none_of_the_words_to_avoid() -> None:
    assert _bad([(code.value, PLACEHOLDER.sub("", nl)) for code, (_, nl) in REASON_TEXT.items()]) == []
