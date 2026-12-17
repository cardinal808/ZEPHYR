"""The panel's texts for websocket errors equal Home Assistant's (REVIEW-audit-consistentie A3/A4).

The backend sends a ``translation_key`` from ``translations/<lang>.json`` → ``exceptions``; the
panel shows its own copy under ``ws_errors`` (no extra loading). Both must say the same.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("lang", ["nl", "en"])
def test_the_panel_says_what_home_assistant_says(lang: str) -> None:
    panel = json.loads((ROOT / "frontend" / "src" / "locales" / f"{lang}.json").read_text(encoding="utf-8"))["ws_errors"]
    ha = json.loads((ROOT / "custom_components" / "zephyr" / "translations" / f"{lang}.json").read_text(encoding="utf-8"))["exceptions"]
    assert {key: ha[key]["message"] for key in panel} == panel
