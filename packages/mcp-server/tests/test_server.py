from __future__ import annotations

import json
from urllib.error import URLError

import pytest

from batchin_mcp import server
from batchin_mcp.server import RESOURCES, TOOLS, handle_request


def test_mcp_tools_registration():
    tool_names = [t["name"] for t in TOOLS]
    expected = [
        "chat_completion",
        "batch_submit",
        "usage_query",
        "quote",
        "vaas_verify_receipt",
        "vaas_get_receipt",
        "batchin_query_pricing",
        "batchin_agent_trace_run",
        "batchin_model_fallback",
    ]
    for exp in expected:
        assert exp in tool_names, f"Missing MCP tool: {exp}"
    serialized_tools = json.dumps(TOOLS)
    forbidden_console_route = "-".join(["gpt", "6.3", "astra"])
    assert forbidden_console_route not in serialized_tools
    assert '"kimi-k3"' not in serialized_tools


def test_mcp_resources_registration():
    uris = [r["uri"] for r in RESOURCES]
    assert "batchin://docs/agents" in uris
    assert "batchin://docs/pricing" in uris
    assert "batchin://openapi" in uris
    assert "batchin://catalog/models" in uris


def test_initialize_negotiates_supported_protocol_version():
    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2025-06-18"},
    }
    resp = handle_request(req)
    assert resp is not None
    assert resp["result"]["protocolVersion"] == "2025-06-18"

    fallback_resp = handle_request(
        {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}}
    )
    assert fallback_resp is not None
    assert fallback_resp["result"]["protocolVersion"] == "2024-11-05"


def test_json_rpc_tools_list():
    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    resp = handle_request(req)
    assert resp is not None
    assert resp["id"] == 1
    assert "tools" in resp["result"]
    assert len(resp["result"]["tools"]) >= 9


def test_json_rpc_resources_read():
    req = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "resources/read",
        "params": {"uri": "batchin://docs/agents"},
    }
    resp = handle_request(req)
    assert resp is not None
    assert resp["id"] == 2
    contents = resp["result"]["contents"]
    assert len(contents) == 1
    assert "BatchIn agent guide" in contents[0]["text"]


def test_base_url_scheme_validation(monkeypatch):
    monkeypatch.setenv("BATCHIN_API_KEY", "test-key")
    monkeypatch.setenv("BATCHIN_API_BASE_URL", "file:///etc/passwd")
    resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "usage_query", "arguments": {}},
        }
    )
    assert resp is not None
    assert resp["result"]["isError"] is True
    assert "http://" in resp["result"]["content"][0]["text"]


def test_all_9_mcp_tools_mocked(monkeypatch):
    calls: list[tuple[str, str, dict | None, dict | None, bool]] = []

    def fake_request_json(method, path, *, body=None, query=None, allow_anonymous=False):
        calls.append((method, path, dict(body) if body else None, dict(query) if query else None, allow_anonymous))
        if path == "/v1/models":
            return {
                "data": [
                    {"id": "kimi-k3.1-pro"},
                    {"id": "kimi-k3.2-flash"},
                    {"id": "glm-5.3"},
                    {"id": "deepseek-v4.1-flash"},
                ]
            }
        return {"ok": True, "path": path, "method": method}

    monkeypatch.setattr(server, "_request_json", fake_request_json)

    # 1. chat_completion
    r1 = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "chat_completion",
                "arguments": {"model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": "hi"}]},
            },
        }
    )
    assert r1["result"]["structuredContent"]["path"] == "/v1/chat/completions"

    # 2. batch_submit requires input_file_id
    r2_missing = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {"name": "batch_submit", "arguments": {"endpoint": "/v1/chat/completions"}},
        }
    )
    assert r2_missing["result"]["isError"] is True
    assert "input_file_id" in r2_missing["result"]["content"][0]["text"]

    r2_ok = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {"name": "batch_submit", "arguments": {"input_file_id": "file_abc"}},
        }
    )
    assert r2_ok["result"]["structuredContent"]["path"] == "/v1/batches"

    # 3. usage_query
    r3 = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 14,
            "method": "tools/call",
            "params": {"name": "usage_query", "arguments": {"view": "cost-breakdown"}},
        }
    )
    assert r3["result"]["structuredContent"]["path"] == "/v1/usage/cost-breakdown"

    # 4. quote
    r4 = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 15,
            "method": "tools/call",
            "params": {
                "name": "quote",
                "arguments": {"model": "glm-5.4", "estimated_input_tokens": 100, "estimated_output_tokens": 50},
            },
        }
    )
    assert r4["result"]["structuredContent"]["path"] == "/v1/quote"

    # 5 & 6. vaas_verify_receipt & vaas_get_receipt must URL-encode record_id
    r5 = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 16,
            "method": "tools/call",
            "params": {"name": "vaas_verify_receipt", "arguments": {"record_id": "rec/1?x=2"}},
        }
    )
    assert r5["result"]["structuredContent"]["path"] == "/v1/vaas/verify/rec%2F1%3Fx%3D2"

    r6 = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 17,
            "method": "tools/call",
            "params": {"name": "vaas_get_receipt", "arguments": {"record_id": "rec/1?x=2"}},
        }
    )
    assert r6["result"]["structuredContent"]["path"] == "/v1/vaas/rec%2F1%3Fx%3D2/bundle"

    # 7. batchin_query_pricing
    r7 = handle_request(
        {"jsonrpc": "2.0", "id": 18, "method": "tools/call", "params": {"name": "batchin_query_pricing", "arguments": {}}}
    )
    assert "data" in r7["result"]["structuredContent"]

    # 8. batchin_agent_trace_run
    r8 = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 19,
            "method": "tools/call",
            "params": {"name": "batchin_agent_trace_run", "arguments": {"run_id": "run_9"}},
        }
    )
    assert r8["result"]["structuredContent"]["path"] == "/v1/usage/logs"

    # 9. batchin_model_fallback uses public catalog only
    r9 = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 20,
            "method": "tools/call",
            "params": {"name": "batchin_model_fallback", "arguments": {"tier": "mid"}},
        }
    )
    chain = r9["result"]["structuredContent"]["fallback_chain"]
    assert chain == ["kimi-k3.2-flash", "glm-5.3", "deepseek-v4.1-flash"]
    assert isinstance(URLError, type)
