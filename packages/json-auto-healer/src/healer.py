"""Zero-Token Deterministic JSON Auto-Healer & Grammar Repair Engine.

Offline, zero-dependency Python implementation for repairing malformed or
context-truncated JSON completion outputs from LLMs.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass
class JsonHealResult:
    ok: bool
    original: str
    healed_text: str
    parsed: Any | None
    fixes: list[str] = field(default_factory=list)
    schema_valid: bool = True
    schema_errors: list[str] = field(default_factory=list)
    latency_ms: float = 0.0


def strip_markdown_and_preamble(raw: str) -> tuple[str, bool]:
    text = (raw or "").strip()
    stripped_prose = False

    open_fence = text.find("```")
    if open_fence != -1:
        body_start = open_fence + 3
        if text[body_start : body_start + 4].lower() == "json":
            body_start += 4
        close_fence = text.find("```", body_start)
        if close_fence != -1:
            text = text[body_start:close_fence].strip()
            stripped_prose = True
        elif open_fence == 0:
            text = text[body_start:].strip()
            stripped_prose = True

    if not stripped_prose:
        first_brace = text.find("{")
        first_bracket = text.find("[")
        start_idx = -1
        if first_brace != -1 and first_bracket != -1:
            start_idx = min(first_brace, first_bracket)
        elif first_brace != -1:
            start_idx = first_brace
        elif first_bracket != -1:
            start_idx = first_bracket

        if start_idx > 0:
            text = text[start_idx:].strip()
            stripped_prose = True

    return text, stripped_prose


def _escape_internal_quotes(text: str) -> tuple[str, bool]:
    n = len(text)
    out: list[str] = []
    changed = False
    i = 0

    while i < n:
        ch = text[i]
        if ch != '"':
            out.append(ch)
            i += 1
            continue

        prev = i - 1
        while prev >= 0 and text[prev] in (" ", "\t", "\r", "\n"):
            prev -= 1
        is_value_string = prev >= 0 and text[prev] == ":"

        out.append('"')
        i += 1
        escape = False

        while i < n:
            c = text[i]
            if escape:
                out.append(c)
                escape = False
                i += 1
                continue
            if c == "\\":
                out.append(c)
                escape = True
                i += 1
                continue
            if c == '"':
                if is_value_string:
                    j = i + 1
                    while j < n and text[j] in (" ", "\t", "\r", "\n"):
                        j += 1
                    if j < n and text[j] not in (",", "}", "]"):
                        out.append('\\"')
                        changed = True
                        i += 1
                        continue
                out.append('"')
                i += 1
                break
            out.append(c)
            i += 1

    return "".join(out), changed


def repair_json_syntax(input_text: str) -> tuple[str, list[str]]:
    text = input_text.strip()
    fixes: list[str] = []

    if not text:
        return "{}", ["Empty input defaulted to empty object"]

    single_quote_key = re.compile(r"([{,][ \t]*)'([a-zA-Z0-9_.-]+)'[ \t]*:")
    if single_quote_key.search(text):
        text = single_quote_key.sub(r'\1"\2":', text)
        fixes.append("Converted single-quoted keys to standard double quotes")

    unquoted_key = re.compile(r"([{,\n][ \t]*)([a-zA-Z_][a-zA-Z0-9_-]*)[ \t]*:")
    if unquoted_key.search(text):
        text = unquoted_key.sub(r'\1"\2":', text)
        fixes.append("Quoted bare unquoted identifier keys")

    single_quote_val = re.compile(r":[ \t]*'([^']*)'")
    if single_quote_val.search(text):
        text = single_quote_val.sub(r': "\1"', text)
        fixes.append("Normalized single-quoted string values to double quotes")

    missing_comma = re.compile(r'(["\d\]}truefalsenull])[ \t]*\n[ \t]*(["{a-zA-Z_])')
    if missing_comma.search(text):
        text = missing_comma.sub(r"\1,\n\2", text)
        fixes.append("Injected missing commas between line-separated properties")

    if unquoted_key.search(text):
        text = unquoted_key.sub(r'\1"\2":', text)

    trailing_comma = re.compile(r",[ \t\r\n]*([}\]])")
    if trailing_comma.search(text):
        text = trailing_comma.sub(r"\1", text)
        fixes.append("Removed illegal trailing commas before closing braces/brackets")

    text, escaped_changed = _escape_internal_quotes(text)
    if escaped_changed:
        fixes.append("Escaped illegal internal double-quotes inside string values")

    in_string = False
    escape_next = False
    brace_stack: list[str] = []
    last_structural_char: str | None = None

    for char in text:
        if escape_next:
            escape_next = False
            continue
        if char == "\\":
            escape_next = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if not in_string:
            if char in ("{", "["):
                brace_stack.append(char)
                last_structural_char = char
            elif char in (":", ","):
                last_structural_char = char
            elif char == "}":
                if brace_stack and brace_stack[-1] == "{":
                    brace_stack.pop()
                last_structural_char = char
            elif char == "]":
                if brace_stack and brace_stack[-1] == "[":
                    brace_stack.pop()
                last_structural_char = char

    if in_string:
        text += '"'
        fixes.append("Auto-closed unterminated string literal at EOF")
        if brace_stack and brace_stack[-1] == "{" and last_structural_char in ("{", ","):
            text += ": null"
            fixes.append("Injected null placeholder for cut-off key without value")
    elif brace_stack and brace_stack[-1] == "{" and last_structural_char in ("{", ","):
        trimmed_end = text.rstrip()
        if trimmed_end.endswith('"') and len(trimmed_end) >= 2 and trimmed_end.rfind('"', 0, -1) != -1:
            text += ": null"
            fixes.append("Injected null placeholder for cut-off key string")

    trimmed_end = text.rstrip()
    if trimmed_end.endswith(","):
        text = trimmed_end[:-1]
    if text.rstrip().endswith(":"):
        text = text.rstrip() + " null"
        fixes.append("Injected null value for dangling key colon")

    while brace_stack:
        open_char = brace_stack.pop()
        if open_char == "{":
            text += "}"
            fixes.append("Auto-closed unterminated object brace '}'")
        elif open_char == "[":
            text += "]"
            fixes.append("Auto-closed unterminated array bracket ']'")

    return text, fixes


def auto_heal_json(raw_input: str, schema: Mapping[str, Any] | None = None) -> JsonHealResult:
    t0 = time.perf_counter()
    fixes: list[str] = []

    cleaned, stripped_prose = strip_markdown_and_preamble(raw_input)
    if stripped_prose:
        fixes.append("Stripped conversational prose preamble / markdown fences")

    syntax_repaired, syntax_fixes = repair_json_syntax(cleaned)
    fixes.extend(syntax_fixes)

    parsed = None
    parse_ok = False

    try:
        parsed = json.loads(syntax_repaired)
        parse_ok = True
    except Exception as err:
        try:
            trimmed = re.sub(r",[ \t\r\n]*([}\]])", r"\1", syntax_repaired).strip()
            parsed = json.loads(trimmed)
            parse_ok = True
            fixes.append("Applied secondary cleanup pass to complete parsing")
        except Exception:
            parse_ok = False
            fixes.append(f"json.loads fatal: {err}")

    schema_errors: list[str] = []

    if parse_ok and schema and isinstance(parsed, dict):
        required = schema.get("required") or []
        props = schema.get("properties") or {}
        for req_key in required:
            if req_key in ("__proto__", "constructor", "prototype"):
                continue
            if req_key not in parsed or parsed[req_key] is None:
                schema_errors.append(f"Missing required property: '{req_key}'")
                prop_def = props.get(req_key, {})
                ptype = prop_def.get("type", "string")
                default_val = prop_def.get("default")
                if default_val is None:
                    if ptype == "string":
                        default_val = ""
                    elif ptype in ("number", "integer"):
                        default_val = 0
                    elif ptype == "boolean":
                        default_val = False
                    elif ptype == "array":
                        default_val = []
                    elif ptype == "object":
                        default_val = {}
                parsed[req_key] = default_val
                fixes.append(f"Injected default for missing schema key '{req_key}'")

    latency_ms = round((time.perf_counter() - t0) * 1000, 3)
    healed_text = json.dumps(parsed, indent=2) if parse_ok else syntax_repaired

    return JsonHealResult(
        ok=parse_ok,
        original=raw_input,
        healed_text=healed_text,
        parsed=parsed,
        fixes=fixes,
        schema_valid=parse_ok and (not schema or all(k in parsed for k in (schema.get("required") or []))),
        schema_errors=schema_errors,
        latency_ms=latency_ms,
    )
