"""Repository-wide conformance checks across SDKs, VaaS crypto, MCP, healer, and resilience."""

from __future__ import annotations

import hashlib
import httpx

from batchin import AsyncBatchIn, AuthenticationError, BatchIn, RateLimitError
from batchin_batch_tools import build_jsonl, estimate_batch_cost, validate_jsonl
from batchin_json_healer import auto_heal_json
from batchin_mcp.server import TOOLS, handle_request
from batchin_resilience import (
    BudgetExceededError,
    PromptGuard,
    ReasoningStreamParser,
    SessionBudgetGuard,
    redact_pii,
    split_reasoning,
)
from batchin_vaas import generate_keypair, sign_bundle, verify_bundle


def test_conformance_public_catalog_shape_and_chat_roundtrip() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={
                    "object": "list",
                    "data": [
                        {"id": "kimi-k3.1-pro", "object": "model", "owned_by": "batchin"},
                        {"id": "deepseek-v4.1-flash", "object": "model", "owned_by": "batchin"},
                    ],
                },
            )
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-conf",
                    "object": "chat.completion",
                    "model": "deepseek-v4.1-flash",
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    transport = httpx.MockTransport(handler)
    with BatchIn(api_key="test-key", transport=transport) as client:
        models = client.models.list()
        assert [m["id"] for m in models["data"]] == ["kimi-k3.1-pro", "deepseek-v4.1-flash"]
        resp = client.chat.completions.create(
            model="deepseek-v4.1-flash",
            messages=[{"role": "user", "content": "ping"}],
        )
        assert resp["choices"][0]["message"]["content"] == "OK"


def test_conformance_vaas_bundle_and_zdr_healer_integration() -> None:
    guard = PromptGuard(redact_pii_enabled=True, redact_secrets_enabled=True)
    clean_prompt, findings = guard.process(
        {
            "model": "deepseek-v4.1-flash",
            "messages": [{"role": "user", "content": "ts=1735593339 email=user@example.com key=AKIAIOSFODNN7EXAMPLE"}],
        }
    )
    assert len(findings) == 1
    content = clean_prompt["messages"][0]["content"]
    assert "1735593339" in content
    assert "[REDACTED_EMAIL]" in content
    assert "[REDACTED_SECRET]" in content
    assert "192.168.0.1" in redact_pii("host 192.168.0.1")

    healed = auto_heal_json('```json\n{"url": "https://batchin.tech/v1?q=1", ok: true')
    assert healed.ok is True
    assert healed.parsed == {"url": "https://batchin.tech/v1?q=1", "ok": True}

    priv_hex, _ = generate_keypair()
    in_hash = "sha256:" + hashlib.sha256(b"prompt").hexdigest()
    out_hash = "sha256:" + hashlib.sha256(b"response").hexdigest()
    receipt, evidence = sign_bundle(
        record_id="vaas_conf_01",
        receipt_payload={"model": "deepseek-v4.1-flash", "tokens": 6},
        evidence_payload={"record_id": "vaas_conf_01", "input_hash": in_hash, "output_hash": out_hash},
        private_key_hex=priv_hex,
    )
    assert verify_bundle(receipt=receipt, evidence=evidence)["valid"] is True


def test_conformance_mcp_surface_matches_contract() -> None:
    init_resp = handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
    )
    assert init_resp is not None
    assert init_resp["result"]["protocolVersion"] == "2025-06-18"
    tools_resp = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert tools_resp is not None
    assert len(tools_resp["result"]["tools"]) == len(TOOLS)
    assert isinstance(AuthenticationError("unauth", 401), Exception)
    assert isinstance(RateLimitError("rl", 429), Exception)
    assert AsyncBatchIn is not None


def test_conformance_batch_tools_thinking_and_budget_guard() -> None:
    jsonl = build_jsonl(
        [
            {"model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": "Audit cash flows"}]},
        ]
    )
    report = validate_jsonl(jsonl)
    assert report.ok is True
    estimate = estimate_batch_cost(jsonl, estimated_output_tokens_per_request=256)
    assert estimate.all_models_priced is True
    assert estimate.total_cost_usd > 0

    parser = ReasoningStreamParser()
    parser.feed("<think>check balances</think>OK")
    parser.flush()
    assert parser.result == split_reasoning("<think>check balances</think>OK")

    guard = SessionBudgetGuard(max_usd=estimate.total_cost_usd + 0.01, max_requests=2)
    guard.check_affordability(estimated_usd=estimate.total_cost_usd, requests=1)
    guard.record_usage(cost_usd=estimate.total_cost_usd, prompt_tokens=estimate.estimated_input_tokens, completion_tokens=256)
    try:
        guard.record_usage(cost_usd=0.05, requests=1)
        raise AssertionError("Expected BudgetExceededError")
    except BudgetExceededError as exc:
        assert exc.metric == "usd"
