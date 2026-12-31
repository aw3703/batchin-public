from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from batchin_batch_tools import build_jsonl, estimate_batch_cost, split_jsonl, validate_jsonl  # noqa: E402
from batchin_batch_tools.cli import main  # noqa: E402


def test_build_and_validate_jsonl_chat_and_responses() -> None:
    payload = build_jsonl(
        [
            {"model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": "Hello"}]},
            {"custom_id": "resp-1", "model": "glm-5.3", "input": "Extract revenue"},
        ]
    )
    report = validate_jsonl(payload)
    assert report.ok is True
    assert report.total_lines == 2
    assert report.valid_lines == 2
    assert report.models == {"deepseek-v4.1-flash": 1, "glm-5.3": 1}
    assert report.estimated_input_tokens > 0
    assert report.errors == ()


def test_validate_catches_duplicates_malformed_json_and_missing_fields() -> None:
    bad = "\n".join(
        [
            json.dumps(
                {
                    "custom_id": "dup-1",
                    "method": "POST",
                    "url": "/v1/chat/completions",
                    "body": {"model": "glm-5.3", "messages": [{"role": "user", "content": "ok"}]},
                }
            ),
            json.dumps(
                {
                    "custom_id": "dup-1",
                    "method": "POST",
                    "url": "/v1/chat/completions",
                    "body": {"model": "glm-5.3", "messages": [{"role": "user", "content": "dup"}]},
                }
            ),
            "{broken-json",
            json.dumps(
                {
                    "custom_id": "missing-msgs",
                    "method": "POST",
                    "url": "/v1/chat/completions",
                    "body": {"model": "glm-5.3", "messages": []},
                }
            ),
        ]
    )
    report = validate_jsonl(bad)
    assert report.ok is False
    codes = [e.code for e in report.errors]
    assert "duplicate_custom_id" in codes
    assert "invalid_json" in codes
    assert "missing_messages" in codes


def test_split_jsonl_by_request_count_and_byte_cap() -> None:
    payload = build_jsonl(
        [
            {"custom_id": f"r-{i}", "model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": "ping " * 10}]}
            for i in range(5)
        ]
    )
    shards_by_count = split_jsonl(payload, max_requests=2)
    assert len(shards_by_count) == 3
    assert [validate_jsonl(s).valid_lines for s in shards_by_count] == [2, 2, 1]

    first_line_len = len(payload.splitlines()[0].encode("utf-8"))
    shards_by_bytes = split_jsonl(payload, max_requests=100, max_bytes=first_line_len * 2 + 1)
    assert len(shards_by_bytes) == 3

    with pytest.raises(ValueError, match="exceeds max_bytes"):
        split_jsonl(payload, max_bytes=32)


def test_estimate_batch_cost_handles_known_discount_and_unknown_models() -> None:
    payload = build_jsonl(
        [
            {"custom_id": "k1", "model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": "hello"}]},
            {"custom_id": "u1", "model": "custom-internal-model", "messages": [{"role": "user", "content": "hello"}]},
        ]
    )
    est = estimate_batch_cost(payload, estimated_output_tokens_per_request=100, discount_rate=0.5)
    assert est.valid is True
    assert est.all_models_priced is False
    assert est.unknown_models == ("custom-internal-model",)
    assert est.total_cost_usd > 0
    assert est.discount_rate == 0.5
    assert est.by_model["custom-internal-model"]["priced"] is False


def test_batch_tools_cli_validate_split_estimate(tmp_path: Path, capsys) -> None:
    src = tmp_path / "jobs.jsonl"
    src.write_text(
        build_jsonl(
            [
                {"custom_id": "a", "model": "glm-5.3", "messages": [{"role": "user", "content": "hi"}]},
                {"custom_id": "b", "model": "glm-5.3", "messages": [{"role": "user", "content": "yo"}]},
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert main(["validate", str(src), "--json"]) == 0
    val_out = json.loads(capsys.readouterr().out)
    assert val_out["ok"] is True
    assert val_out["valid_lines"] == 2

    out_dir = tmp_path / "shards"
    assert main(["split", str(src), "--out-dir", str(out_dir), "--max-requests", "1"]) == 0
    split_out = json.loads(capsys.readouterr().out)
    assert split_out["shards"] == 2
    assert (out_dir / "jobs.part-0001.jsonl").exists()
    assert (out_dir / "jobs.part-0002.jsonl").exists()

    assert main(["estimate", str(src), "--json"]) == 0
    est_out = json.loads(capsys.readouterr().out)
    assert est_out["valid"] is True
    assert est_out["all_models_priced"] is True
    assert est_out["total_cost_usd"] > 0

    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"custom_id":"only"}\n', encoding="utf-8")
    assert main(["validate", str(bad), "--json"]) == 1
    bad_out = json.loads(capsys.readouterr().out)
    assert bad_out["ok"] is False
