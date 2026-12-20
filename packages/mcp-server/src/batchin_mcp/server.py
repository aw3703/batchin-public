"""JSON-RPC handler for BatchIn MCP tooling."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from typing import Any

JSON_RPC_VERSION = "2.0"
DEFAULT_API_BASE_URL = "https://api.batchin.tech"
TOOLS = [
    {
        "name": "chat_completion",
        "description": "Call BatchIn /v1/chat/completions across open-source frontier models.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {
                    "type": "string",
                    "description": "Model ID from /v1/models (e.g. kimi-k3.1-pro, minimax-m4, glm-5.4, deepseek-v4-pro, deepseek-v4.1-flash).",
                },
                "messages": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "OpenAI-compatible list of role/content messages.",
                },
                "max_tokens": {"type": "integer", "description": "Maximum tokens to generate."},
                "temperature": {"type": "number", "description": "Sampling temperature (0.0 to 2.0)."},
            },
            "required": ["model", "messages"],
        },
        "annotations": {
            "title": "Create chat completion",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "batch_submit",
        "description": "Submit a BatchIn /v1/batches job.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_file_id": {"type": "string", "description": "Uploaded JSONL file ID."},
                "endpoint": {"type": "string", "description": "Target endpoint, e.g. /v1/chat/completions."},
                "completion_window": {"type": "string", "description": "Completion SLA window, e.g. 24h."},
            },
        },
        "annotations": {
            "title": "Submit batch job",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "usage_query",
        "description": "Query BatchIn usage data.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "view": {
                    "type": "string",
                    "enum": ["summary", "logs", "meter-events", "cost-breakdown", "by-api-key"],
                    "description": "Usage view to query (defaults to summary).",
                },
                "limit": {"type": "integer", "description": "Maximum rows to return."},
            },
        },
        "annotations": {
            "title": "Query usage",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "quote",
        "description": "Create a BatchIn USD cost quote.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "Model ID to quote."},
                "estimated_input_tokens": {"type": "integer", "description": "Estimated prompt tokens."},
                "estimated_output_tokens": {"type": "integer", "description": "Estimated completion tokens."},
            },
            "required": ["model", "estimated_input_tokens", "estimated_output_tokens"],
        },
        "annotations": {
            "title": "Request quote",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    },
    {
        "name": "vaas_verify_receipt",
        "description": "Verify cryptographic VaaS receipt and Ed25519 signature proof for an inference or batch task.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record_id": {"type": "string", "description": "VaaS audit record identifier."},
            },
            "required": ["record_id"],
        },
        "annotations": {
            "title": "Verify VaaS Receipt",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "vaas_get_receipt",
        "description": "Fetch cryptographic VaaS receipt bundle, input/output hash, and Merkle proof by record ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "record_id": {"type": "string", "description": "VaaS audit record identifier."},
            },
            "required": ["record_id"],
        },
        "annotations": {
            "title": "Get VaaS Evidence Bundle",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "batchin_query_pricing",
        "description": "Query real-time USD token, batch, and multimodal pricing rates across all available models.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
        "annotations": {
            "title": "Query Model Pricing",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "batchin_agent_trace_run",
        "description": "Trace and correlate multi-step autonomous agent runs with run_id, step_id, tool calls, and cumulative VaaS spend.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string", "description": "Optional agent run identifier."},
                "limit": {"type": "integer", "description": "Maximum log entries to return."},
            },
        },
        "annotations": {
            "title": "Trace Agent Run",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "batchin_model_fallback",
        "description": "Query intelligent fallback model hierarchy based on required reasoning tier, max latency, and context length.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {
                    "type": "string",
                    "enum": ["high", "mid", "low"],
                    "description": "Target reasoning tier (defaults to high).",
                },
            },
        },
        "annotations": {
            "title": "Get Model Fallback Hierarchy",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
]
RESOURCES = [
    {
        "uri": "batchin://docs/agents",
        "name": "BatchIn agent guide",
        "description": "Agent-facing BatchIn product boundaries, API entry points, billing posture, and MCP usage notes.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "batchin://docs/pricing",
        "name": "BatchIn pricing and billing guide",
        "description": "Machine-readable summary of token, media, VaaS, capacity, and workspace billing surfaces.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "batchin://openapi",
        "name": "BatchIn OpenAPI",
        "description": "Location and usage notes for the public OpenAPI 3.1 contract.",
        "mimeType": "application/json",
    },
    {
        "uri": "batchin://catalog/models",
        "name": "BatchIn model catalog",
        "description": "Model catalog discovery pointer for customer-callable models and route status.",
        "mimeType": "application/json",
    },
]


@dataclass(frozen=True)
class BatchInClientConfig:
    base_url: str
    api_key: str
    timeout_seconds: float


class BatchInClientError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, payload: Any | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


def _ok(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": JSON_RPC_VERSION, "id": request_id, "result": result}


def _fail(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": JSON_RPC_VERSION, "id": request_id, "error": {"code": code, "message": message}}


def _load_client_config() -> BatchInClientConfig:
    api_key = os.getenv("BATCHIN_API_KEY", "").strip()
    if not api_key:
        raise BatchInClientError("BATCHIN_API_KEY is required for BatchIn MCP tool calls.")
    base_url = (os.getenv("BATCHIN_API_BASE_URL") or os.getenv("BATCHIN_API_URL") or DEFAULT_API_BASE_URL).strip().rstrip("/")
    if not base_url.startswith(("https://", "http://")):
        raise BatchInClientError("BATCHIN_API_BASE_URL must be an HTTP(S) URL.")
    try:
        timeout_seconds = max(1.0, min(float(os.getenv("BATCHIN_MCP_TIMEOUT_SECONDS", "60")), 300.0))
    except ValueError:
        timeout_seconds = 60.0
    return BatchInClientConfig(base_url=base_url, api_key=api_key, timeout_seconds=timeout_seconds)


def _json_tool_result(payload: Any) -> dict[str, Any]:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    return {"content": [{"type": "text", "text": text}], "structuredContent": payload}


def _decode_json_or_text(raw: bytes) -> Any:
    text = raw.decode("utf-8", errors="replace")
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"text": text}


def _resource_contents(uri: str) -> dict[str, Any]:
    if uri == "batchin://docs/agents":
        return {
            "uri": uri,
            "mimeType": "text/markdown",
            "text": (
                "# BatchIn agent guide\n\n"
                "BatchIn exposes an OpenAI-compatible Model API, Video API, Spend & Billing, VaaS, "
                "Dedicated Capacity, and Agent Accounts / Workloads / Payments. Start from MCP, agents.md, "
                "llms.txt, the OpenAPI spec, and the API catalog. Customer-callable operations require API-key "
                "authentication and workspace entitlement checks."
            ),
        }
    if uri == "batchin://docs/pricing":
        return {
            "uri": uri,
            "mimeType": "text/markdown",
            "text": (
                "# BatchIn pricing and billing guide\n\n"
                "BatchIn bills model requests by token, Video API tasks by task or media unit, VaaS by receipt "
                "and retention features, and dedicated capacity by reserved throughput, endpoint, compute-hour, "
                "or managed deployment terms."
            ),
        }
    if uri == "batchin://openapi":
        return {
            "uri": uri,
            "mimeType": "application/json",
            "text": json.dumps(
                {"openapi": "3.1", "url": "https://api.batchin.tech/openapi.json", "baseUrl": "https://api.batchin.tech/v1"}
            ),
        }
    if uri == "batchin://catalog/models":
        return {
            "uri": uri,
            "mimeType": "application/json",
            "text": json.dumps(
                {"catalog": "https://batchin.tech/en/models", "api": "https://api.batchin.tech/v1/models", "status": "workspace scoped"}
            ),
        }
    raise KeyError(uri)


def _request_json(
    method: str,
    path: str,
    *,
    body: Mapping[str, Any] | None = None,
    query: Mapping[str, Any] | None = None,
) -> Any:
    config = _load_client_config()
    filtered_query = {key: value for key, value in dict(query or {}).items() if value is not None and value != ""}
    url = f"{config.base_url}{path}"
    if filtered_query:
        url = f"{url}?{urlencode(filtered_query, doseq=True)}"
    data = None
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {config.api_key}",
        "User-Agent": "batchin-mcp-server/0.1.0",
    }
    if body is not None:
        data = json.dumps(dict(body), ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=config.timeout_seconds) as response:
            return _decode_json_or_text(response.read())
    except HTTPError as exc:
        payload = _decode_json_or_text(exc.read())
        raise BatchInClientError(
            f"BatchIn API returned HTTP {exc.code} for {path}.",
            status_code=exc.code,
            payload=payload,
        ) from exc
    except URLError as exc:
        raise BatchInClientError(f"BatchIn API request failed for {path}: {exc.reason}") from exc


def _required(arguments: Mapping[str, Any], key: str) -> Any:
    value = arguments.get(key)
    if value is None or value == "":
        raise ValueError(f"Missing required argument: {key}")
    return value


def _tool_error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, BatchInClientError):
        payload: dict[str, Any] = {"error": str(exc)}
        if exc.status_code is not None:
            payload["status_code"] = exc.status_code
        if exc.payload is not None:
            payload["response"] = exc.payload
        return {"isError": True, **_json_tool_result(payload)}
    return {"isError": True, **_json_tool_result({"error": str(exc)})}


def _handle_tool_call(name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
    if name == "chat_completion":
        try:
            payload = {key: value for key, value in arguments.items() if value is not None}
            payload["model"] = _required(arguments, "model")
            payload["messages"] = _required(arguments, "messages")
            return _json_tool_result(_request_json("POST", "/v1/chat/completions", body=payload))
        except Exception as exc:
            return _tool_error(exc)
    if name == "batch_submit":
        try:
            payload = {key: value for key, value in arguments.items() if value is not None}
            return _json_tool_result(_request_json("POST", "/v1/batches", body=payload))
        except Exception as exc:
            return _tool_error(exc)
    if name == "usage_query":
        try:
            view = str(arguments.get("view") or "summary").strip().strip("/")
            allowed_views = {"summary", "logs", "meter-events", "cost-breakdown", "by-api-key"}
            if view not in allowed_views:
                raise ValueError(f"usage_query view must be one of: {', '.join(sorted(allowed_views))}")
            query = {key: value for key, value in arguments.items() if key != "view"}
            return _json_tool_result(_request_json("GET", f"/v1/usage/{view}", query=query))
        except Exception as exc:
            return _tool_error(exc)
    if name == "quote":
        try:
            payload = {key: value for key, value in arguments.items() if value is not None}
            payload["model"] = _required(arguments, "model")
            payload["estimated_input_tokens"] = _required(arguments, "estimated_input_tokens")
            payload["estimated_output_tokens"] = _required(arguments, "estimated_output_tokens")
            return _json_tool_result(_request_json("POST", "/v1/quote", body=payload))
        except Exception as exc:
            return _tool_error(exc)
    if name == "vaas_verify_receipt":
        try:
            record_id = _required(arguments, "record_id")
            return _json_tool_result(_request_json("GET", f"/v1/vaas/verify/{record_id}"))
        except Exception as exc:
            return _tool_error(exc)
    if name == "vaas_get_receipt":
        try:
            record_id = _required(arguments, "record_id")
            return _json_tool_result(_request_json("GET", f"/v1/vaas/{record_id}/bundle"))
        except Exception as exc:
            return _tool_error(exc)
    if name == "batchin_query_pricing":
        try:
            # Pricing metadata is account-scoped and is returned with the live
            # catalog. Do not synthesize prices in the public connector.
            return _json_tool_result(_request_json("GET", "/v1/models"))
        except Exception as exc:
            return _tool_error(exc)
    if name == "batchin_agent_trace_run":
        try:
            query = {key: value for key, value in arguments.items() if value is not None}
            return _json_tool_result(_request_json("GET", "/v1/usage/logs", query=query))
        except Exception as exc:
            return _tool_error(exc)
    if name == "batchin_model_fallback":
        try:
            models_data = _request_json("GET", "/v1/models")
            reasoning_tier = str(arguments.get("tier") or "high").lower()
            fallbacks = {
                "high": ["kimi-k3.1-pro", "deepseek-v4-pro", "glm-5.4", "minimax-m4", "qwen3.8-max"],
                "mid": ["minimax-m4", "glm-5.4", "deepseek-v4.1-flash", "kimi-k3"],
                "low": ["deepseek-v4.1-flash", "qwen3.8-flash", "glm-5.3-flash"],
            }
            chain = fallbacks.get(reasoning_tier, fallbacks["mid"])
            available = [m.get("id") for m in models_data.get("data", [])] if isinstance(models_data, dict) else []
            available_set = set(available)
            return _json_tool_result({
                "tier": reasoning_tier,
                "fallback_chain": [model for model in chain if model in available_set],
                "available_models": available,
                "selection": "catalog_intersection",
            })
        except Exception as exc:
            return _tool_error(exc)
    raise KeyError(name)


def handle_request(request: Mapping[str, Any]) -> dict[str, Any] | None:
    """Handle a single JSON-RPC MCP request."""
    request_id = request.get("id")
    if request.get("jsonrpc") != JSON_RPC_VERSION:
        return _fail(request_id, -32600, "Invalid JSON-RPC version")

    method = request.get("method")
    if method == "initialize":
        return _ok(
            request_id,
            {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "batchin-mcp-server", "version": "0.1.0"},
                "capabilities": {"tools": {}, "resources": {}},
            },
        )
    if method == "ping":
        return _ok(request_id, {})
    if method == "tools/list":
        return _ok(request_id, {"tools": TOOLS})
    if method == "prompts/list":
        return _ok(request_id, {"prompts": []})
    if method == "resources/list":
        return _ok(request_id, {"resources": RESOURCES})
    if method == "resources/read":
        params = request.get("params")
        if not isinstance(params, Mapping):
            return _fail(request_id, -32602, "resources/read params must be an object")
        uri = params.get("uri")
        if not isinstance(uri, str):
            return _fail(request_id, -32602, "resources/read requires a uri")
        try:
            return _ok(request_id, {"contents": [_resource_contents(uri)]})
        except KeyError:
            return _fail(request_id, -32602, f"Unknown resource: {uri}")
    if method == "tools/call":
        params = request.get("params")
        if not isinstance(params, Mapping):
            return _fail(request_id, -32602, "tools/call params must be an object")
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or not isinstance(arguments, Mapping):
            return _fail(request_id, -32602, "Invalid tool call")
        try:
            return _ok(request_id, _handle_tool_call(name, arguments))
        except KeyError:
            return _fail(request_id, -32601, f"Unknown tool: {name}")
    if method in {"notifications/initialized", "notifications/cancelled"} and "id" not in request:
        return None
    return _fail(request_id, -32601, f"Method not found: {method}")


def main() -> None:
    """Run a newline-delimited JSON-RPC loop over stdin/stdout."""
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            request = json.loads(text)
        except json.JSONDecodeError:
            print(json.dumps(_fail(None, -32700, "Parse error")), flush=True)
            continue
        response = handle_request(request)
        if response is not None:
            print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
