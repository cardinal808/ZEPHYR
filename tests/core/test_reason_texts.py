"""Audit #13: the reasons have a text everywhere they are shown, with the same codes."""

from __future__ import annotations

import json
from pathlib import Path

from zephyr_core.engine import REASON_TEXT, ReasonCode

ROOT = Path(__file__).resolve().parents[2]


def test_every_reason_has_a_text_in_the_log_ha_and_the_panel() -> None:
    codes = {c.value for c in ReasonCode}
    assert {c.value for c in REASON_TEXT} == codes
    for lang in ("en", "nl"):
        ha = json.loads((ROOT / "custom_components/zephyr/translations" / f"{lang}.json").read_text(encoding="utf-8"))
        assert set(ha["entity"]["sensor"]["reason"]["state"]) == codes, lang
        panel = json.loads((ROOT / "frontend/src/locales" / f"{lang}.json").read_text(encoding="utf-8"))
        assert set(panel["diag"]["exec_why"]) == codes, lang
