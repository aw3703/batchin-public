"""JSON-RPC handler for BatchIn MCP tooling."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen

JSON_RPC_VERSION = "2.0"
SERVER_VERSION = "0.2.1"
SUPPORTED_PROTOCOL_VERSIONS = {"2025-06-18", "2025-03-26", "2024-11-05"}
DEFAULT_API_BASE_URL = "https://api.batchin.tech"

TOOLS = [
    {
        "name": "chat_completion",
        "description": (
            "Run a synchronous, USD-billed OpenAI-compatible chat completion via POST /v1/chat/completions "
            "on open-weight frontier & multimodal models (kimi-k3.1-pro, kimi-k3.2-flash, glm-5.4, deepseek-v4-pro, "
            "deepseek-v4.1-flash, qwen3.8-max). Use this tool for interactive, single-request inference; "
            "use batch_submit instead for high-volume asynchronous jobs, quote or batchin_query_pricing "
            "beforehand to estimate USD cost, and batchin_model_fallback to pick an available model chain. "
            "Each billable call deducts USD from workspace balance and returns an OpenAI completion object "
            "with choices, token usage, and a VaaS receipt record ID. Fails with isError=true on HTTP 401 "
            "(missing/invalid BATCHIN_API_KEY), 402 (insufficient balance), or 429 (rate limit)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {
                    "type": "string",
                    "description": "Model ID from batchin_query_pricing or /v1/models (e.g. kimi-k3.1-pro, kimi-k3.2-flash, glm-5.4, deepseek-v4-pro, qwen3.8-max).",
                },
                "messages": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "role": {"type": "string", "enum": ["system", "user", "assistant", "tool"]},
                            "content": {"type": "string"},
                        },
                        "required": ["role", "content"],
                    },
                    "description": "Ordered OpenAI-format conversation messages.",
                },
                "max_tokens": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Optional upper bound on generated completion tokens.",
                },
                "temperature": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 2.0,
                    "description": "Optional sampling temperature between 0.0 (deterministic) and 2.0.",
                },
            },
            "required": ["model", "messages"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Completion identifier."},
                "model": {"type": "string", "description": "Executed model ID."},
                "choices": {"type": "array", "description": "Generated message choices."},
                "usage": {"type": "object", "description": "Prompt, completion, and total token counts."},
            },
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
        "description": (
            "Submit an asynchronous, non-idempotent batch inference job via POST /v1/batches for offline "
            "or bulk JSONL workloads. Use batch_submit instead of chat_completion when processing many "
            "independent prompts that tolerate asynchronous completion (for example, a 24h window); use "
            "quote first if you want a pre-flight USD cost estimate. Submitting creates a billable batch "
            "job immediately and returns a batch job object containing the batch id, initial status, and "
            "request counts for subsequent polling. Returns isError=true if BATCHIN_API_KEY is missing, "
            "balance is insufficient (HTTP 402), or the payload is rejected (HTTP 400/422)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_file_id": {
                    "type": "string",
                    "description": "Identifier of an uploaded BatchIn JSONL input file.",
                },
                "endpoint": {
                    "type": "string",
                    "default": "/v1/chat/completions",
                    "description": "Target inference endpoint for each JSONL line (defaults to /v1/chat/completions).",
                },
                "completion_window": {
                    "type": "string",
                    "default": "24h",
                    "description": "Target asynchronous SLA completion window, e.g. 24h.",
                },
            },
            "required": ["input_file_id"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Created batch job ID for status polling."},
                "status": {"type": "string", "description": "Initial batch lifecycle status (e.g. validating, in_progress)."},
                "endpoint": {"type": "string", "description": "Target inference endpoint."},
                "completion_window": {"type": "string", "description": "Assigned completion window."},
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
        "description": (
            "Read account-level token consumption, USD spend, and request logs from GET /v1/usage/{view}. "
            "Use usage_query for aggregate billing and usage reporting across the workspace; use "
            "batchin_agent_trace_run instead when correlating steps within a specific agent run_id, or "
            "vaas_get_receipt/vaas_verify_receipt when auditing cryptographic proofs for a single request. "
            "Select view='summary' (default) for totals, 'logs' for recent request rows, 'meter-events' "
            "for raw billing meter records, 'cost-breakdown' for spend grouped by model, or 'by-api-key' "
            "for per-key attribution. Requires BATCHIN_API_KEY; returns JSON rows or summary metrics "
            "truncated to limit when provided."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "view": {
                    "type": "string",
                    "enum": ["summary", "logs", "meter-events", "cost-breakdown", "by-api-key"],
                    "default": "summary",
                    "description": "Usage report view: summary (default), logs, meter-events, cost-breakdown, or by-api-key.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "description": "Optional maximum number of rows to return for list views such as logs or meter-events.",
                },
            },
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "view": {"type": "string", "description": "Queried usage view."},
                "data": {"type": "array", "description": "Usage log or breakdown entries when querying a list view."},
                "total_tokens": {"type": "integer", "description": "Aggregate tokens consumed (summary view)."},
                "total_cost_usd": {"type": "number", "description": "Aggregate USD spend (summary view)."},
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
        "description": (
            "Calculate a pre-flight USD cost estimate for a specific model and token budget via POST /v1/quote. "
            "Use quote right before chat_completion or batch_submit when you already know the target model "
            "and estimated input/output token counts; use batchin_query_pricing instead to browse all "
            "available models and their per-1M-token rates. Returns estimated USD input cost, output cost, "
            "and total cost without executing inference or debiting workspace balance. Requires "
            "BATCHIN_API_KEY and returns isError=true if the model ID is unknown or authentication fails."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {
                    "type": "string",
                    "description": "Canonical BatchIn model ID to quote (e.g. deepseek-v4-pro, kimi-k3.1-pro).",
                },
                "estimated_input_tokens": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Estimated number of prompt/input tokens.",
                },
                "estimated_output_tokens": {
                    "type": "integer",
                    "minimum": 0,
                    "description": "Estimated number of completion/output tokens.",
                },
            },
            "required": ["model", "estimated_input_tokens", "estimated_output_tokens"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "Quoted model identifier."},
                "currency": {"type": "string", "description": "Billing currency (USD)."},
                "estimated_total_usd": {"type": "number", "description": "Estimated total request cost in USD."},
            },
        },
        "annotations": {
            "title": "Request quote",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "vaas_verify_receipt",
        "description": (
            "Run server-side cryptographic verification of a BatchIn VaaS (Verifiable AI as a Service) "
            "Ed25519 receipt and SHA-256 hash integrity via GET /v1/vaas/verify/{record_id}. Use "
            "vaas_verify_receipt when you want a pass/fail verification verdict for an inference or batch "
            "record; pair with vaas_get_receipt when you also need to download the full raw signed "
            "evidence bundle and Merkle proof for offline storage or third-party verification. Returns a "
            "JSON verification report with valid flag and check details, or isError=true (HTTP 404/401) "
            "if record_id does not exist or BATCHIN_API_KEY is missing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "record_id": {
                    "type": "string",
                    "description": "VaaS audit record identifier returned by a prior billable inference or batch call.",
                },
            },
            "required": ["record_id"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "record_id": {"type": "string", "description": "Verified VaaS record identifier."},
                "valid": {"type": "boolean", "description": "Whether Ed25519 signature and hash checks passed."},
                "checks": {"type": "array", "description": "Per-check verification outcomes."},
            },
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
        "description": (
            "Download the raw VaaS cryptographic evidence bundle—including signed receipt payload, "
            "RFC 8032 Ed25519 signature, public key, input/output SHA-256 hashes, and Merkle proof—via "
            "GET /v1/vaas/{record_id}/bundle. Use vaas_get_receipt when archiving audit artifacts or "
            "running offline verification with batchin-vaas; use vaas_verify_receipt instead if you only "
            "need a quick server-side pass/fail validity check. Requires BATCHIN_API_KEY and returns "
            "isError=true (HTTP 404) if the record_id is not found."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "record_id": {
                    "type": "string",
                    "description": "VaaS audit record identifier whose signed evidence bundle to retrieve.",
                },
            },
            "required": ["record_id"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "record_id": {"type": "string", "description": "VaaS record identifier."},
                "receipt": {"type": "object", "description": "Signed receipt payload, hash, signature, and public key."},
                "evidence": {"type": "object", "description": "Input/output SHA-256 hashes and detached signature."},
            },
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
        "description": (
            "Fetch the live BatchIn model catalog and per-1M-token USD pricing across all available "
            "open-source and multimodal models via GET /v1/models. Use batchin_query_pricing for model "
            "discovery and comparing unit rates across models; use quote instead to compute the exact "
            "USD cost for a specific request's token counts, or batchin_model_fallback to select an "
            "ordered resilience chain by reasoning tier. Works both authenticated (account-scoped rates) "
            "and unauthenticated (public USD catalog) and returns an OpenAI-style list with data[], "
            "pricing_version, and per-model context length and USD rates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "object": {"type": "string", "description": "Collection type ('list')."},
                "data": {"type": "array", "description": "Available model objects with id, context_length, and USD pricing."},
                "pricing_version": {"type": "string", "description": "Active public pricing catalog version."},
            },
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
        "description": (
            "Query execution logs correlated to a multi-step autonomous agent run via GET /v1/usage/logs, "
            "returning step latency, model IDs, token counts, and cumulative USD VaaS spend. Use "
            "batchin_agent_trace_run to inspect a specific agent run_id; use usage_query instead for "
            "workspace-wide aggregates or per-key breakdowns, and vaas_get_receipt/vaas_verify_receipt "
            "for cryptographic proof of an individual step. When run_id is omitted, returns the most "
            "recent workspace usage logs; when limit is set, truncates results to at most limit entries "
            "(newest first). Requires BATCHIN_API_KEY."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {
                    "type": "string",
                    "description": "Optional agent run identifier to filter correlated steps. Omit to fetch the latest logs.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "default": 50,
                    "description": "Maximum number of log entries to return (newest first, defaults to API page size).",
                },
            },
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "array", "description": "Ordered log entries matching the optional run_id filter."},
                "total": {"type": "integer", "description": "Total matching records when provided by the API."},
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
        "description": (
            "Return an ordered fallback chain of live open-source frontier models matched against the "
            "current /v1/models catalog for a requested reasoning tier ('high', 'mid', or 'low'). Call "
            "batchin_model_fallback before chat_completion when designing resilient multi-model failover "
            "sequences; use batchin_query_pricing instead if you need full pricing and metadata for every "
            "model. Defaults to tier='high' when omitted, intersects the tier's curated flagship order "
            "with live catalog availability, works with or without BATCHIN_API_KEY, and returns "
            "fallback_chain, available_models, and selection metadata."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {
                    "type": "string",
                    "enum": ["high", "mid", "low"],
                    "default": "high",
                    "description": "Target reasoning capability tier: 'high' (flagship coding/reasoning, default), 'mid' (balanced cost/quality), or 'low' (fastest/lowest cost).",
                },
            },
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "description": "Resolved reasoning tier ('high', 'mid', or 'low')."},
                "fallback_chain": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ordered list of live model IDs available for this tier.",
                },
                "available_models": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "All model IDs currently returned by /v1/models.",
                },
                "selection": {"type": "string", "description": "Selection strategy ('catalog_intersection')."},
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


def _is_placeholder_key(api_key: str) -> bool:
    lowered = api_key.strip().lower()
    return not lowered or "placeholder" in lowered or lowered in {"your-batchin-api-key", "sk-batchin-live-example-token"}


def _load_client_config(*, allow_anonymous: bool = False) -> BatchInClientConfig:
    api_key = os.getenv("BATCHIN_API_KEY", "").strip()
    if not api_key and not allow_anonymous:
        raise BatchInClientError(
            "BATCHIN_API_KEY is not set in the MCP process environment. "
            "Configure your BatchIn API key before invoking authenticated tools."
        )
    if allow_anonymous and _is_placeholder_key(api_key):
        api_key = ""
    base_url = (os.getenv("BATCHIN_API_BASE_URL") or DEFAULT_API_BASE_URL).strip().rstrip("/")
    if base_url.endswith("/v1"):
        base_url = base_url[:-3]
    parsed_url = urlparse(base_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise BatchInClientError(
            "BATCHIN_API_BASE_URL must be a valid http:// or https:// URL."
        )
    timeout_raw = os.getenv("BATCHIN_TIMEOUT_SECONDS", "30").strip()
    try:
        timeout_seconds = max(1.0, float(timeout_raw))
    except ValueError:
        timeout_seconds = 30.0
    return BatchInClientConfig(base_url=base_url, api_key=api_key, timeout_seconds=timeout_seconds)


def _decode_json_or_text(raw: bytes) -> Any:
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}


def _json_tool_result(payload: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "content": [
            {
                "type": "text",
                "text": json.dumps(payload, ensure_ascii=False, indent=2),
            }
        ]
    }
    if isinstance(payload, dict):
        result["structuredContent"] = payload
    return result


def _resource_contents(uri: str) -> dict[str, Any]:
    if uri == "batchin://docs/agents":
        return {
            "uri": uri,
            "mimeType": "text/markdown",
            "text": (
                "# BatchIn agent guide\n\n"
                "- Public discovery: https://batchin.tech/agents.md and https://batchin.tech/.well-known/mcp\n"
                "- OpenAPI: https://api.batchin.tech/openapi.json\n"
                "- Authenticated catalog: GET https://api.batchin.tech/v1/models\n"
                "- Never hardcode or commit BATCHIN_API_KEY; supply it via environment variables.\n"
            ),
        }
    if uri == "batchin://docs/pricing":
        return {
            "uri": uri,
            "mimeType": "text/markdown",
            "text": (
                "# BatchIn pricing and billing guide\n\n"
                "- Live USD rates and account-scoped pricing come from https://api.batchin.tech/v1/models and https://batchin.tech/pricing.md.\n"
                "- Batch, media, VaaS, and payment readiness are reported by the live API and vary by account entitlement.\n"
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
    allow_anonymous: bool = False,
) -> Any:
    config = _load_client_config(allow_anonymous=allow_anonymous)
    filtered_query = {key: value for key, value in dict(query or {}).items() if value is not None and value != ""}
    url = f"{config.base_url}{path}"
    if filtered_query:
        url = f"{url}?{urlencode(filtered_query, doseq=True)}"
    data = None
    headers = {
        "Accept": "application/json",
        "User-Agent": f"batchin-mcp-server/{SERVER_VERSION}",
    }
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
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
    else:
        payload = {"error": str(exc)}
    return {
        "isError": True,
        "content": [
            {
                "type": "text",
                "text": json.dumps(payload, ensure_ascii=False, indent=2),
            }
        ],
    }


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
            payload["input_file_id"] = _required(arguments, "input_file_id")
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
            record_id = quote(str(_required(arguments, "record_id")), safe="")
            return _json_tool_result(_request_json("GET", f"/v1/vaas/verify/{record_id}"))
        except Exception as exc:
            return _tool_error(exc)
    if name == "vaas_get_receipt":
        try:
            record_id = quote(str(_required(arguments, "record_id")), safe="")
            return _json_tool_result(_request_json("GET", f"/v1/vaas/{record_id}/bundle"))
        except Exception as exc:
            return _tool_error(exc)
    if name == "batchin_query_pricing":
        try:
            # Public USD catalog is readable with or without an API key;
            # authenticated keys receive workspace-scoped catalog metadata.
            return _json_tool_result(_request_json("GET", "/v1/models", allow_anonymous=True))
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
            models_data = _request_json("GET", "/v1/models", allow_anonymous=True)
            reasoning_tier = str(arguments.get("tier") or "high").lower()
            fallbacks = {
                "high": ["kimi-k3.1-pro", "deepseek-v4-pro", "glm-5.4", "qwen3.8-max"],
                "mid": ["kimi-k3.2-flash", "glm-5.3", "deepseek-v4.1-flash"],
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
        params = request.get("params") if isinstance(request.get("params"), Mapping) else {}
        requested_ver = params.get("protocolVersion") if isinstance(params, Mapping) else None
        protocol_version = requested_ver if isinstance(requested_ver, str) and requested_ver in SUPPORTED_PROTOCOL_VERSIONS else "2024-11-05"
        return _ok(
            request_id,
            {
                "protocolVersion": protocol_version,
                "serverInfo": {"name": "batchin-mcp-server", "version": SERVER_VERSION},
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
