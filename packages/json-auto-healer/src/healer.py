"""Zero-Token Deterministic JSON Auto-Healer & Grammar Repair Engine.

Offline, zero-dependency Python string-aware Pushdown Automaton (PDA) lexer
for repairing malformed or context-truncated JSON completion outputs from LLMs.
"""

from __future__ import annotations

import json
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
        lang_end = body_start
        while lang_end < len(text) and (text[lang_end].isalnum() or text[lang_end] in ("_", "-")):
            lang_end += 1
        if lang_end > body_start:
            if lang_end < len(text) and text[lang_end] in ("\n", "\r"):
                body_start = lang_end
            elif text[body_start:lang_end].lower() == "json":
                body_start = lang_end

        close_fence = text.find("```", body_start)
        if close_fence != -1:
            text = text[body_start:close_fence].strip()
            stripped_prose = True
        else:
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


def _is_ws(ch: str) -> bool:
    return ch in (" ", "\t", "\r", "\n")


def _is_ident_start(ch: str) -> bool:
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ch in ("_", "$")


def _is_ident_cont(ch: str) -> bool:
    return _is_ident_start(ch) or ("0" <= ch <= "9") or ch == "-"


def _peek_next_non_ws(text: str, idx: int) -> tuple[str, int, bool]:
    crossed_nl = False
    j = idx
    n = len(text)
    while j < n and _is_ws(text[j]):
        if text[j] == "\n":
            crossed_nl = True
        j += 1
    return (text[j] if j < n else ""), j, crossed_nl


def _looks_like_structural_followup(text: str, pos_after_quote: int) -> bool:
    ch, pos, crossed_nl = _peek_next_non_ws(text, pos_after_quote)
    if not ch or ch in (",", "}", "]"):
        return True
    if not crossed_nl:
        return False
    if ch in ('"', "'", "{", "["):
        return True
    if _is_ident_start(ch):
        k = pos
        while k < len(text) and _is_ident_cont(text[k]):
            k += 1
        after_ch, _, _ = _peek_next_non_ws(text, k)
        if after_ch == ":":
            return True
    return False


def _strip_trailing_odd_backslashes(buf: str) -> tuple[str, bool]:
    count = 0
    idx = len(buf) - 1
    while idx >= 0 and buf[idx] == "\\":
        count += 1
        idx -= 1
    if count % 2 == 1:
        return buf[:-1], True
    return buf, False


def repair_json_syntax(input_text: str) -> tuple[str, list[str]]:
    trimmed = input_text.strip()
    fixes: list[str] = []
    seen_fixes: set[str] = set()

    def add_fix(msg: str) -> None:
        if msg not in seen_fixes:
            seen_fixes.add(msg)
            fixes.append(msg)

    if not trimmed:
        return "{}", ["Empty input defaulted to empty object"]

    # Fast-path: valid strict JSON returns untouched (zero risk to weird strings)
    try:
        json.loads(trimmed)
        return trimmed, []
    except Exception:
        pass

    n = len(trimmed)
    out: list[str] = []
    stack: list[str] = []
    expect = "VALUE"  # VALUE | KEY_OR_CLOSE | COLON | COMMA_OR_CLOSE
    root_started = False
    root_closed = False
    i = 0

    def push_comma_if_missing() -> None:
        nonlocal expect
        if expect == "COMMA_OR_CLOSE" and stack:
            out.append(",")
            add_fix("Injected missing commas between properties/elements")
            expect = "KEY_OR_CLOSE" if stack[-1] == "{" else "VALUE"

    while i < n:
        if root_closed:
            if trimmed[i:].strip():
                add_fix("Trimmed trailing prose after balanced root JSON")
            break

        ch = trimmed[i]

        if _is_ws(ch):
            out.append(ch)
            i += 1
            continue

        if ch in ("{", "["):
            if expect == "COLON":
                out.append(": ")
                add_fix("Injected missing colon between object key and value")
            else:
                push_comma_if_missing()
            out.append(ch)
            stack.append(ch)
            root_started = True
            expect = "KEY_OR_CLOSE" if ch == "{" else "VALUE"
            i += 1
            continue

        if ch in ("}", "]"):
            expected_close = ("}" if stack[-1] == "{" else "]") if stack else None
            for k in range(len(out) - 1, -1, -1):
                if out[k].strip() == "":
                    continue
                if out[k] == ",":
                    out[k] = ""
                    add_fix("Removed illegal trailing commas before closing braces/brackets")
                elif out[k] in (":", ": "):
                    out.append(" null")
                    add_fix("Injected null value for dangling key colon")
                elif expect == "COLON" and stack and stack[-1] == "{":
                    out.append(": null")
                    add_fix("Injected null placeholder for key without value")
                break

            if expected_close == ch:
                stack.pop()
                out.append(ch)
                if not stack and root_started:
                    root_closed = True
                expect = "COMMA_OR_CLOSE"
            elif expected_close is not None:
                add_fix(f"Ignored mismatched closing delimiter '{ch}'")
            i += 1
            continue

        if ch == ":":
            if expect == "COLON" or (stack and stack[-1] == "{"):
                out.append(":")
                expect = "VALUE"
            i += 1
            continue

        if ch == ",":
            if expect == "COMMA_OR_CLOSE" and stack:
                out.append(",")
                expect = "KEY_OR_CLOSE" if stack[-1] == "{" else "VALUE"
            else:
                add_fix("Removed redundant comma")
            i += 1
            continue

        if ch in ('"', "'"):
            if expect == "COLON":
                out.append(": ")
                add_fix("Injected missing colon between object key and value")
                expect = "VALUE"
            else:
                push_comma_if_missing()

            quote_char = ch
            in_obj_key = bool(stack and stack[-1] == "{" and expect == "KEY_OR_CLOSE")
            is_val = not in_obj_key

            if quote_char == "'":
                add_fix(
                    "Converted single-quoted keys to standard double quotes"
                    if in_obj_key
                    else "Normalized single-quoted string values to double quotes"
                )

            buf = ['"']
            i += 1
            closed = False

            while i < n:
                c = trimmed[i]
                if c == "\\":
                    if i + 1 >= n:
                        add_fix("Dropped dangling escape backslash before EOF")
                        i += 1
                        break
                    next_c = trimmed[i + 1]
                    if quote_char == "'" and next_c == "'":
                        buf.append("'")
                    else:
                        buf.append("\\" + next_c)
                    i += 2
                    continue
                if c == quote_char:
                    if quote_char == '"' and is_val and not _looks_like_structural_followup(trimmed, i + 1):
                        buf.append('\\"')
                        add_fix("Escaped illegal internal double-quotes inside string values")
                        i += 1
                        continue
                    buf.append('"')
                    i += 1
                    closed = True
                    break
                if quote_char == "'" and c == '"':
                    buf.append('\\"')
                    i += 1
                    continue
                if c == "\n":
                    buf.append("\\n")
                    i += 1
                    continue
                if c == "\r":
                    buf.append("\\r")
                    i += 1
                    continue
                if c == "\t":
                    buf.append("\\t")
                    i += 1
                    continue
                buf.append(c)
                i += 1

            str_token = "".join(buf)
            if not closed:
                str_token, stripped = _strip_trailing_odd_backslashes(str_token)
                if stripped:
                    add_fix("Dropped dangling escape backslash before EOF")
                str_token += '"'
                add_fix("Auto-closed unterminated string literal at EOF")

            out.append(str_token)
            expect = "COLON" if in_obj_key else "COMMA_OR_CLOSE"
            continue

        if ch == "-" or ("0" <= ch <= "9"):
            if expect == "COLON":
                out.append(": ")
                add_fix("Injected missing colon before numeric value")
            else:
                push_comma_if_missing()
            start = i
            i += 1
            while i < n and (trimmed[i].isdigit() or trimmed[i] in ("e", "E", ".", "+", "-")):
                i += 1
            num_tok = trimmed[start:i]
            while num_tok and num_tok[-1] in (".", "e", "E", "+", "-"):
                num_tok = num_tok[:-1]
            if not num_tok:
                num_tok = "0"
            out.append(num_tok)
            expect = "COMMA_OR_CLOSE"
            continue

        if _is_ident_start(ch):
            start = i
            while i < n and _is_ident_cont(trimmed[i]):
                i += 1
            word = trimmed[start:i]
            after_ch, _, _ = _peek_next_non_ws(trimmed, i)

            if after_ch == ":" and stack and stack[-1] == "{":
                push_comma_if_missing()
                out.append(f'"{word}"')
                add_fix("Quoted bare unquoted identifier keys")
                expect = "COLON"
                continue

            if word in ("true", "false", "null"):
                if expect == "COLON":
                    out.append(": ")
                else:
                    push_comma_if_missing()
                out.append(word)
                expect = "COMMA_OR_CLOSE"
                continue

            if i >= n:
                if "true".startswith(word):
                    out.append("true")
                    add_fix("Completed truncated boolean literal 'true'")
                    expect = "COMMA_OR_CLOSE"
                    continue
                if "false".startswith(word):
                    out.append("false")
                    add_fix("Completed truncated boolean literal 'false'")
                    expect = "COMMA_OR_CLOSE"
                    continue
                if "null".startswith(word):
                    out.append("null")
                    add_fix("Completed truncated literal 'null'")
                    expect = "COMMA_OR_CLOSE"
                    continue

            if expect == "KEY_OR_CLOSE" and stack and stack[-1] == "{":
                out.append(f'"{word}"')
                add_fix("Quoted truncated bare key identifier")
                expect = "COLON"
            else:
                if expect == "COLON":
                    out.append(": ")
                else:
                    push_comma_if_missing()
                out.append(json.dumps(word))
                add_fix(f"Quoted bare string token '{word}'")
                expect = "COMMA_OR_CLOSE"
            continue

        i += 1

    assembled = "".join(out)
    for k in range(len(assembled) - 1, -1, -1):
        if _is_ws(assembled[k]):
            continue
        if assembled[k] == ",":
            assembled = assembled[:k]
            add_fix("Removed trailing comma at EOF")
        break

    if stack and stack[-1] == "{":
        if expect == "COLON":
            assembled += ": null"
            add_fix("Injected null placeholder for cut-off key string")
        elif assembled.rstrip().endswith(":"):
            assembled = assembled.rstrip() + " null"
            add_fix("Injected null value for dangling key colon")
    elif assembled.rstrip().endswith(":"):
        assembled = assembled.rstrip() + " null"
        add_fix("Injected null value for dangling key colon")

    while stack:
        open_char = stack.pop()
        if open_char == "{":
            assembled += "}"
            add_fix("Auto-closed unterminated object brace '}'")
        elif open_char == "[":
            assembled += "]"
            add_fix("Auto-closed unterminated array bracket ']'")

    return assembled, fixes


def auto_heal_json(raw_input: str, schema: Mapping[str, Any] | None = None) -> JsonHealResult:
    t0 = time.perf_counter()
    fixes: list[str] = []

    cleaned, stripped_prose = strip_markdown_and_preamble(raw_input)
    if stripped_prose:
        fixes.append("Stripped conversational prose preamble / markdown fences")

    syntax_repaired, syntax_fixes = repair_json_syntax(cleaned)
    fixes.extend(syntax_fixes)

    parsed: Any = None
    parse_ok = False

    try:
        parsed = json.loads(syntax_repaired)
        parse_ok = True
    except Exception as err:
        parse_ok = False
        fixes.append(f"json.loads fatal: {err}")

    schema_errors: list[str] = []
    schema_valid = parse_ok

    if parse_ok and schema is not None:
        expected_type = schema.get("type")
        if isinstance(parsed, list):
            if expected_type and expected_type != "array":
                schema_errors.append(f"Expected schema type '{expected_type}', got 'array'")
                schema_valid = False
        elif isinstance(parsed, dict):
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
            schema_valid = all(
                k in parsed for k in required if k not in ("__proto__", "constructor", "prototype")
            )
        elif expected_type:
            schema_errors.append(f"Expected schema type '{expected_type}', got '{type(parsed).__name__}'")
            schema_valid = False

    latency_ms = round((time.perf_counter() - t0) * 1000, 3)
    healed_text = json.dumps(parsed, indent=2) if parse_ok else syntax_repaired

    return JsonHealResult(
        ok=parse_ok,
        original=raw_input,
        healed_text=healed_text,
        parsed=parsed,
        fixes=fixes,
        schema_valid=schema_valid,
        schema_errors=schema_errors,
        latency_ms=latency_ms,
    )
