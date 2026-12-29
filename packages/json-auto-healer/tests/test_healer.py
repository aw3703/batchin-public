from __future__ import annotations

import json
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
if str(PKG_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PKG_ROOT / "src"))

from healer import auto_heal_json  # noqa: E402


def test_pathological_100_cases() -> None:
    fixtures_path = PKG_ROOT / "tests" / "fixtures" / "pathological_json_100.json"
    cases = json.loads(fixtures_path.read_text(encoding="utf-8"))
    assert len(cases) == 100
    passed = 0
    for case in cases:
        res = auto_heal_json(case["raw"], case.get("schema"))
        if res.ok and res.schema_valid:
            passed += 1
    assert passed == 100


def test_linear_time_whitespace_fence() -> None:
    raw = "```json\n" + (" " * 15000) + '{"status": "ok"}' + (" " * 15000)
    res = auto_heal_json(raw)
    assert res.ok is True
    assert res.parsed == {"status": "ok"}
    assert res.latency_ms < 200.0
