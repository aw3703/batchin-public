"""Offline validator, builder, splitter, and pre-flight cost estimator for Batch API JSONL."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_MAX_BYTES = 100 * 1024 * 1024
DEFAULT_MAX_REQUESTS = 50_000
MAX_CUSTOM_ID_LENGTH = 512
SUPPORTED_BATCH_URLS = ("/v1/chat/completions", "/v1/responses")

# Reference public BatchIn text model rates (USD per 1M input / output tokens).
# Offline estimates only; live rates and account entitlements come from GET /v1/models.
DEFAULT_REFERENCE_RATES: dict[str, tuple[float, float]] = {
    "kimi-k3.1-pro": (0.48, 2.40),
    "glm-5.4": (0.55, 1.75),
    "glm-5.3": (0.155, 0.485),
    "glm-5.3-flash": (0.038, 0.125),
    "deepseek-v4-pro": (0.45, 1.35),
    "deepseek-v4.1-flash": (0.072, 0.288),
    "qwen3.8-max": (0.95, 2.85),
    "qwen3.8-flash": (0.060, 0.240),
}


@dataclass(frozen=True)
class BatchValidationError:
    """Single JSONL validation issue anchored to a 1-indexed line number."""

    line: int
    code: str
    message: str
    custom_id: str | None = None


@dataclass(frozen=True)
class BatchValidationReport:
    """Structured summary of a validated Batch JSONL payload."""

    ok: bool
    total_lines: int
    valid_lines: int
    byte_size: int
    models: dict[str, int]
    estimated_input_tokens: int
    errors: tuple[BatchValidationError, ...]


@dataclass(frozen=True)
class BatchCostEstimate:
    """Offline pre-flight token and USD cost estimate for a Batch JSONL payload."""

    valid: bool
    request_count: int
    estimated_input_tokens: int
    estimated_output_tokens: int
    input_cost_usd: float
    output_cost_usd: float
    total_cost_usd: float
    discount_rate: float
    all_models_priced: bool
    unknown_models: tuple[str, ...]
    by_model: dict[str, dict[str, Any]]
    errors: tuple[BatchValidationError, ...]


def _load_source_text(source: str | Path) -> str:
    if isinstance(source, Path):
        return source.read_text(encoding="utf-8")
    if isinstance(source, str):
        return source
    raise TypeError(f"Expected str or pathlib.Path, got {type(source).__name__}")


def _estimate_text_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text.encode("utf-8")) / 3.5))


def _estimate_body_input_tokens(body: Mapping[str, Any]) -> int:
    url_is_messages = "messages" in body
    if url_is_messages and isinstance(body.get("messages"), list):
        tokens = 3
        for msg in body["messages"]:
            tokens += 4
            if isinstance(msg, Mapping):
                content = msg.get("content")
                if isinstance(content, str):
                    tokens += _estimate_text_tokens(content)
                elif content is not None:
                    tokens += _estimate_text_tokens(json.dumps(content, ensure_ascii=False, separators=(",", ":")))
        return tokens

    raw_input = body.get("input")
    if isinstance(raw_input, str):
        return _estimate_text_tokens(raw_input)
    if isinstance(raw_input, list):
        tokens = 3
        for item in raw_input:
            tokens += 4
            if isinstance(item, str):
                tokens += _estimate_text_tokens(item)
            elif isinstance(item, Mapping):
                content = item.get("content")
                if isinstance(content, str):
                    tokens += _estimate_text_tokens(content)
                elif content is not None:
                    tokens += _estimate_text_tokens(json.dumps(content, ensure_ascii=False, separators=(",", ":")))
        return tokens
    return 0


def _validate_positive_int_field(body: Mapping[str, Any], field: str, line_no: int, custom_id: str | None) -> BatchValidationError | None:
    if field not in body or body[field] is None:
        return None
    val = body[field]
    if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
        return BatchValidationError(
            line=line_no,
            code="invalid_token_limit",
            message=f"body.{field} must be a positive integer",
            custom_id=custom_id,
        )
    return None


def validate_jsonl(
    source: str | Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_requests: int = DEFAULT_MAX_REQUESTS,
    allowed_urls: Iterable[str] = SUPPORTED_BATCH_URLS,
) -> BatchValidationReport:
    """Validate OpenAI/BatchIn Batch JSONL structure, custom_id uniqueness, and budgets."""
    if max_bytes <= 0 or max_requests <= 0:
        raise ValueError("max_bytes and max_requests must be positive")

    text = _load_source_text(source)
    raw_bytes = text.encode("utf-8")
    byte_size = len(raw_bytes)
    allowed = tuple(allowed_urls)

    errors: list[BatchValidationError] = []
    if byte_size > max_bytes:
        errors.append(
            BatchValidationError(
                line=0,
                code="file_too_large",
                message=f"Payload byte size {byte_size} exceeds max_bytes={max_bytes}",
            )
        )

    lines = text.splitlines()
    if not lines or not text.strip():
        errors.append(
            BatchValidationError(
                line=1 if lines else 0,
                code="empty_input",
                message="Batch JSONL payload is empty",
            )
        )
        return BatchValidationReport(
            ok=False,
            total_lines=len(lines),
            valid_lines=0,
            byte_size=byte_size,
            models={},
            estimated_input_tokens=0,
            errors=tuple(errors),
        )

    seen_ids: set[str] = set()
    models: dict[str, int] = {}
    valid_lines = 0
    estimated_input_tokens = 0

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            errors.append(BatchValidationError(line=idx, code="blank_line", message="Blank lines are not permitted in Batch JSONL"))
            continue

        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            errors.append(BatchValidationError(line=idx, code="invalid_json", message=f"Invalid JSON: {exc.msg}"))
            continue

        if not isinstance(obj, dict):
            errors.append(BatchValidationError(line=idx, code="invalid_record_type", message="Each JSONL line must be a JSON object"))
            continue

        raw_cid = obj.get("custom_id")
        if not isinstance(raw_cid, str) or not raw_cid.strip():
            errors.append(BatchValidationError(line=idx, code="missing_custom_id", message="custom_id must be a non-empty string"))
            continue
        custom_id = raw_cid.strip()
        if len(custom_id) > MAX_CUSTOM_ID_LENGTH:
            errors.append(
                BatchValidationError(
                    line=idx,
                    code="custom_id_too_long",
                    message=f"custom_id length exceeds {MAX_CUSTOM_ID_LENGTH} characters",
                    custom_id=custom_id[:64],
                )
            )
            continue
        if custom_id in seen_ids:
            errors.append(
                BatchValidationError(
                    line=idx,
                    code="duplicate_custom_id",
                    message=f"Duplicate custom_id '{custom_id}'",
                    custom_id=custom_id,
                )
            )
            continue
        seen_ids.add(custom_id)

        if obj.get("method") != "POST":
            errors.append(
                BatchValidationError(
                    line=idx,
                    code="invalid_method",
                    message="method must be 'POST'",
                    custom_id=custom_id,
                )
            )
            continue

        url = obj.get("url")
        if not isinstance(url, str) or url not in allowed:
            errors.append(
                BatchValidationError(
                    line=idx,
                    code="unsupported_url",
                    message=f"url must be one of {', '.join(allowed)}",
                    custom_id=custom_id,
                )
            )
            continue

        body = obj.get("body")
        if not isinstance(body, dict):
            errors.append(
                BatchValidationError(
                    line=idx,
                    code="missing_body",
                    message="body must be a JSON object",
                    custom_id=custom_id,
                )
            )
            continue

        model = body.get("model")
        if not isinstance(model, str) or not model.strip():
            errors.append(
                BatchValidationError(
                    line=idx,
                    code="missing_model",
                    message="body.model must be a non-empty string",
                    custom_id=custom_id,
                )
            )
            continue
        model_id = model.strip()

        if url == "/v1/chat/completions":
            messages = body.get("messages")
            if not isinstance(messages, list) or not messages:
                errors.append(
                    BatchValidationError(
                        line=idx,
                        code="missing_messages",
                        message="body.messages must be a non-empty list for /v1/chat/completions",
                        custom_id=custom_id,
                    )
                )
                continue
            bad_msg = any(
                not isinstance(m, Mapping) or not isinstance(m.get("role"), str) or not m.get("role") or "content" not in m
                for m in messages
            )
            if bad_msg:
                errors.append(
                    BatchValidationError(
                        line=idx,
                        code="invalid_messages",
                        message="Each item in body.messages must be an object with non-empty 'role' and 'content'",
                        custom_id=custom_id,
                    )
                )
                continue
        elif url == "/v1/responses":
            inp = body.get("input")
            valid_inp = (isinstance(inp, str) and bool(inp.strip())) or (isinstance(inp, list) and len(inp) > 0)
            if not valid_inp:
                errors.append(
                    BatchValidationError(
                        line=idx,
                        code="missing_input",
                        message="body.input must be a non-empty string or array for /v1/responses",
                        custom_id=custom_id,
                    )
                )
                continue

        limit_err = _validate_positive_int_field(body, "max_tokens", idx, custom_id) or _validate_positive_int_field(
            body, "max_output_tokens", idx, custom_id
        )
        if limit_err is not None:
            errors.append(limit_err)
            continue

        valid_lines += 1
        models[model_id] = models.get(model_id, 0) + 1
        estimated_input_tokens += _estimate_body_input_tokens(body)

    if len(lines) > max_requests:
        errors.append(
            BatchValidationError(
                line=max_requests + 1,
                code="too_many_requests",
                message=f"Line count {len(lines)} exceeds max_requests={max_requests}",
            )
        )

    return BatchValidationReport(
        ok=len(errors) == 0,
        total_lines=len(lines),
        valid_lines=valid_lines,
        byte_size=byte_size,
        models=models,
        estimated_input_tokens=estimated_input_tokens,
        errors=tuple(errors),
    )


def build_jsonl(
    items: Iterable[Mapping[str, Any]],
    *,
    default_model: str | None = None,
    default_url: str = "/v1/chat/completions",
) -> str:
    """Serialize batch envelopes or bare chat/responses payloads into validated Batch JSONL."""
    if default_url not in SUPPORTED_BATCH_URLS:
        raise ValueError(f"default_url must be one of {SUPPORTED_BATCH_URLS}")

    lines: list[str] = []
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, Mapping):
            raise TypeError(f"Item {idx} must be a mapping")

        if "body" in item and isinstance(item["body"], Mapping):
            body = dict(item["body"])
            custom_id = str(item.get("custom_id") or f"req-{idx:06d}")
            method = str(item.get("method") or "POST")
            url = str(item.get("url") or default_url)
        else:
            body = dict(item)
            custom_id = str(body.pop("custom_id", None) or f"req-{idx:06d}")
            method = "POST"
            url = "/v1/responses" if "input" in body and "messages" not in body else default_url

        if default_model and not body.get("model"):
            body["model"] = default_model

        record = {
            "custom_id": custom_id,
            "method": method,
            "url": url,
            "body": body,
        }
        lines.append(json.dumps(record, ensure_ascii=False, separators=(",", ":")))

    payload = "\n".join(lines)
    report = validate_jsonl(payload)
    if not report.ok:
        first = report.errors[0]
        raise ValueError(f"Invalid Batch JSONL at line {first.line} ({first.code}): {first.message}")
    return payload


def split_jsonl(
    source: str | Path,
    *,
    max_requests: int = 10_000,
    max_bytes: int = 25 * 1024 * 1024,
) -> list[str]:
    """Split a valid Batch JSONL payload into shards honoring max_requests and max_bytes."""
    if max_requests <= 0 or max_bytes <= 0:
        raise ValueError("max_requests and max_bytes must be positive")

    text = _load_source_text(source)
    report = validate_jsonl(text)
    if not report.ok:
        first = report.errors[0]
        raise ValueError(f"Cannot split invalid JSONL at line {first.line} ({first.code}): {first.message}")

    shards: list[str] = []
    current_lines: list[str] = []
    current_bytes = 0

    for line in text.splitlines():
        line_bytes = len(line.encode("utf-8"))
        if line_bytes > max_bytes:
            raise ValueError(f"Single JSONL line ({line_bytes} bytes) exceeds max_bytes={max_bytes}")

        separator = 1 if current_lines else 0
        if current_lines and (len(current_lines) >= max_requests or current_bytes + separator + line_bytes > max_bytes):
            shards.append("\n".join(current_lines))
            current_lines = [line]
            current_bytes = line_bytes
        else:
            current_lines.append(line)
            current_bytes += separator + line_bytes

    if current_lines:
        shards.append("\n".join(current_lines))
    return shards


def estimate_batch_cost(
    source: str | Path,
    *,
    rates: Mapping[str, tuple[float, float]] | None = None,
    model_override: str | None = None,
    estimated_output_tokens_per_request: int = 256,
    discount_rate: float = 0.0,
) -> BatchCostEstimate:
    """Estimate pre-flight input/output tokens and USD spend for a Batch JSONL payload."""
    if estimated_output_tokens_per_request < 0:
        raise ValueError("estimated_output_tokens_per_request must be non-negative")
    if not (0.0 <= discount_rate < 1.0):
        raise ValueError("discount_rate must be in [0.0, 1.0)")

    text = _load_source_text(source)
    report = validate_jsonl(text)
    if not report.ok:
        return BatchCostEstimate(
            valid=False,
            request_count=report.valid_lines,
            estimated_input_tokens=report.estimated_input_tokens,
            estimated_output_tokens=0,
            input_cost_usd=0.0,
            output_cost_usd=0.0,
            total_cost_usd=0.0,
            discount_rate=discount_rate,
            all_models_priced=False,
            unknown_models=(),
            by_model={},
            errors=report.errors,
        )

    rate_table = dict(DEFAULT_REFERENCE_RATES)
    if rates:
        rate_table.update(rates)

    per_model_inputs: dict[str, int] = {}
    per_model_counts: dict[str, int] = {}
    for line in text.splitlines():
        obj = json.loads(line)
        body = obj["body"]
        model_id = model_override or body["model"].strip()
        per_model_counts[model_id] = per_model_counts.get(model_id, 0) + 1
        per_model_inputs[model_id] = per_model_inputs.get(model_id, 0) + _estimate_body_input_tokens(body)

    multiplier = 1.0 - discount_rate
    total_input_tokens = 0
    total_output_tokens = 0
    total_input_cost = 0.0
    total_output_cost = 0.0
    unknown_models: list[str] = []
    by_model: dict[str, dict[str, Any]] = {}

    for model_id, reqs in sorted(per_model_counts.items()):
        in_toks = per_model_inputs[model_id]
        out_toks = reqs * int(estimated_output_tokens_per_request)
        total_input_tokens += in_toks
        total_output_tokens += out_toks

        rate_pair = rate_table.get(model_id)
        if rate_pair is None:
            unknown_models.append(model_id)
            by_model[model_id] = {
                "requests": reqs,
                "estimated_input_tokens": in_toks,
                "estimated_output_tokens": out_toks,
                "priced": False,
                "input_cost_usd": None,
                "output_cost_usd": None,
                "total_cost_usd": None,
            }
            continue

        in_rate_per_1m, out_rate_per_1m = rate_pair
        in_usd = (in_toks / 1_000_000.0) * in_rate_per_1m * multiplier
        out_usd = (out_toks / 1_000_000.0) * out_rate_per_1m * multiplier
        total_input_cost += in_usd
        total_output_cost += out_usd
        by_model[model_id] = {
            "requests": reqs,
            "estimated_input_tokens": in_toks,
            "estimated_output_tokens": out_toks,
            "priced": True,
            "input_rate_per_1m_usd": in_rate_per_1m,
            "output_rate_per_1m_usd": out_rate_per_1m,
            "input_cost_usd": round(in_usd, 6),
            "output_cost_usd": round(out_usd, 6),
            "total_cost_usd": round(in_usd + out_usd, 6),
        }

    return BatchCostEstimate(
        valid=True,
        request_count=report.valid_lines,
        estimated_input_tokens=total_input_tokens,
        estimated_output_tokens=total_output_tokens,
        input_cost_usd=round(total_input_cost, 6),
        output_cost_usd=round(total_output_cost, 6),
        total_cost_usd=round(total_input_cost + total_output_cost, 6),
        discount_rate=discount_rate,
        all_models_priced=len(unknown_models) == 0,
        unknown_models=tuple(unknown_models),
        by_model=by_model,
        errors=(),
    )
