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


def test_preserves_string_internals_trailing_prose_and_dangling_backslash() -> None:
    raw = (
        '{"url": "https://api.batchin.tech/v1?q=\'abc\'", '
        '"note": "Keep true, key: 1, }", '
        "unquoted_k: 'val'\n"
        '"count": 3}\n\nLet me know if you need more help!'
    )
    res = auto_heal_json(raw)
    assert res.ok is True
    assert res.parsed == {
        "url": "https://api.batchin.tech/v1?q='abc'",
        "note": "Keep true, key: 1, }",
        "unquoted_k": "val",
        "count": 3,
    }

    bs_res = auto_heal_json('{"win": "C:\\\\dir\\')
    assert bs_res.ok is True
    assert bs_res.parsed == {"win": "C:\\dir"}

    arr_res = auto_heal_json("[1, 2]", {"type": "object", "required": ["id"]})
    assert arr_res.ok is True
    assert arr_res.schema_valid is False
    assert arr_res.schema_errors


def test_package_import_batchin_json_healer() -> None:
    from batchin_json_healer import auto_heal_json as pkg_heal

    assert pkg_heal('{"a": 1').parsed == {"a": 1}
