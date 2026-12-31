"""Local Zero-Data-Retention (ZDR) PII & Secret Prompt Guardrails.

Zero-dependency, pure-Python scanners and redactors designed to strip leaked
credentials and personal identifiers from chat/tool payloads before prompts
leave a developer workstation or gateway.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_CARD_RE = re.compile(r"(?<!\w)(?:\d[ -]?){12,18}\d(?!\w)")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:"
    r"\+[1-9]\d{6,14}"
    r"|"
    r"(?:\+[1-9]\d{0,2}[\s.\-])?(?:\(\d{2,4}\)|[1-9]\d{1,3})[\s.\-]\d{3,4}[\s.\-]\d{3,4}(?:[\s.\-]\d{2,4})?"
    r")(?!\w)"
)
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_ISO_DATE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[T\s]\d{1,2}:\d{2}(?::\d{2})?)?$")
_IPV4_OR_VERSION_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){2,3}$")


def _looks_like_phone(candidate: str) -> bool:
    stripped = candidate.strip()
    if _ISO_DATE_RE.match(stripped) or _IPV4_OR_VERSION_RE.match(stripped):
        return False
    # Reject bare dates formatted as YYYY-MM-DD HH:MM where first group is 4 digits (e.g. year 1900-2099) and separator is -
    if re.match(r"^(?:19|20)\d{2}-\d{2}-\d{2}\b", stripped):
        return False
    digits = re.sub(r"\D", "", stripped)
    return 7 <= len(digits) <= 15

_NAMED_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("batchin_live_key", re.compile(r"\bbi_(?:live|test)_[A-Za-z0-9_-]{16,}\b")),
    ("batchin_legacy_key", re.compile(r"\bsk-batchin-[a-f0-9]{32}\b", re.IGNORECASE)),
    ("provider_secret_key", re.compile(r"\bsk-[A-Za-z0-9][A-Za-z0-9_-]{19,}\b")),
    ("github_pat", re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("bearer_token", re.compile(r"\bBearer[ \t]+[A-Za-z0-9._\-]{20,}\b", re.IGNORECASE)),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
)


@dataclass(frozen=True, slots=True)
class SecretFinding:
    kind: str
    path: str
    preview: str


def _looks_like_credit_card(candidate: str) -> bool:
    digits = re.sub(r"\D", "", candidate)
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    should_double = False
    for char in reversed(digits):
        value = int(char)
        if should_double:
            value *= 2
            if value > 9:
                value -= 9
        checksum += value
        should_double = not should_double
    return checksum % 10 == 0


def _redact_pii_string(text: str) -> str:
    text = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = _SSN_RE.sub("[REDACTED_SSN]", text)
    text = _CARD_RE.sub(
        lambda m: "[REDACTED_CARD]" if _looks_like_credit_card(m.group(0)) else m.group(0),
        text,
    )
    text = _PHONE_RE.sub(
        lambda m: "[REDACTED_PHONE]" if _looks_like_phone(m.group(0)) else m.group(0),
        text,
    )
    return text


def _redact_secrets_string(text: str) -> str:
    redacted = text
    for _, pattern in _NAMED_SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED_SECRET]", redacted)
    return redacted


def _walk_transform(value: Any, fn: Any) -> Any:
    if isinstance(value, str):
        return fn(value)
    if isinstance(value, list):
        return [_walk_transform(item, fn) for item in value]
    if isinstance(value, dict):
        return {k: _walk_transform(v, fn) for k, v in value.items()}
    return value


def redact_pii(payload: Any) -> Any:
    """Recursively redact emails, SSNs, Luhn-valid credit cards, and phone numbers."""
    return _walk_transform(deepcopy(payload), _redact_pii_string)


def redact_secrets(payload: Any) -> Any:
    """Recursively redact API keys, cloud credentials, bearer tokens, and JWTs."""
    return _walk_transform(deepcopy(payload), _redact_secrets_string)


def scan_secrets(payload: Any, *, path: str = "$") -> list[SecretFinding]:
    """Scan strings or nested JSON-like payloads for leaked secret tokens."""
    findings: list[SecretFinding] = []
    if isinstance(payload, str):
        for kind, pattern in _NAMED_SECRET_PATTERNS:
            for match in pattern.finditer(payload):
                token = match.group(0)
                preview = f"{token[:4]}...({len(token)} chars)"
                findings.append(SecretFinding(kind=kind, path=path, preview=preview))
        return findings
    if isinstance(payload, list):
        for idx, item in enumerate(payload):
            findings.extend(scan_secrets(item, path=f"{path}[{idx}]"))
        return findings
    if isinstance(payload, dict):
        for key, value in payload.items():
            findings.extend(scan_secrets(value, path=f"{path}.{key}"))
        return findings
    return findings


def sanitize_prompt_payload(
    payload: Any,
    *,
    redact_pii_enabled: bool = True,
    redact_secrets_enabled: bool = True,
) -> Any:
    """Return a sanitized copy of a prompt or OpenAI/Anthropic request body."""
    result = deepcopy(payload)
    if redact_secrets_enabled:
        result = redact_secrets(result)
    if redact_pii_enabled:
        result = redact_pii(result)
    return result


class PromptGuard:
    """Reusable local ZDR guardrail for OpenAI/Anthropic/MCP prompt payloads."""

    def __init__(
        self,
        *,
        redact_pii_enabled: bool = True,
        redact_secrets_enabled: bool = True,
        block_on_secret: bool = False,
    ) -> None:
        self.redact_pii_enabled = redact_pii_enabled
        self.redact_secrets_enabled = redact_secrets_enabled
        self.block_on_secret = block_on_secret

    def process(self, payload: Any) -> tuple[Any, list[SecretFinding]]:
        findings = scan_secrets(payload)
        if self.block_on_secret and findings:
            kinds = ", ".join(sorted({f.kind for f in findings}))
            raise ValueError(f"PromptGuard blocked request containing secrets: {kinds}")
        sanitized = sanitize_prompt_payload(
            payload,
            redact_pii_enabled=self.redact_pii_enabled,
            redact_secrets_enabled=self.redact_secrets_enabled,
        )
        return sanitized, findings
