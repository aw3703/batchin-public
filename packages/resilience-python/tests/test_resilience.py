from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from batchin_resilience import (  # noqa: E402
    HedgedClient,
    PromptGuard,
    redact_pii,
    redact_secrets,
    sanitize_prompt_payload,
    scan_secrets,
)


async def _make_stream(chunks: list[bytes], delay_first: float = 0.0):
    if delay_first > 0:
        await asyncio.sleep(delay_first)
    for chunk in chunks:
        yield chunk


def test_hedged_primary_wins_without_firing_hedge() -> None:
    hedge_called = False

    async def primary():
        return "https://primary.example", {"x-route": "p"}, _make_stream([b"a", b"b"], delay_first=0.005)

    async def secondary():
        nonlocal hedge_called
        hedge_called = True
        return "https://secondary.example", {"x-route": "s"}, _make_stream([b"x"], delay_first=0.005)

    async def run():
        client = HedgedClient(speculative_timeout_seconds=0.1)
        res = await client.execute_stream(primary, secondary)
        chunks = [c async for c in res.byte_iterator]
        return res, chunks

    res, chunks = asyncio.run(run())
    assert res.winner == "primary"
    assert res.hedged_fired is False
    assert hedge_called is False
    assert chunks == [b"a", b"b"]


def test_hedged_secondary_wins_and_cancels_slow_primary() -> None:
    async def primary():
        return "https://primary.example", {}, _make_stream([b"slow"], delay_first=0.25)

    async def secondary():
        return "https://secondary.example", {}, _make_stream([b"fast", b"-2"], delay_first=0.005)

    async def run():
        client = HedgedClient(speculative_timeout_seconds=0.02)
        res = await client.execute_stream(primary, secondary)
        chunks = [c async for c in res.byte_iterator]
        return res, chunks

    res, chunks = asyncio.run(run())
    assert res.winner == "hedge"
    assert res.hedged_fired is True
    assert res.cancelled_loser is True
    assert chunks == [b"fast", b"-2"]
    assert res.headers["x-batchin-hedged-winner"] == "hedge"


def test_hedged_failover_on_primary_error() -> None:
    async def primary():
        raise RuntimeError("primary 503")

    async def secondary():
        return "https://secondary.example", {}, _make_stream([b"recovered"])

    async def run():
        client = HedgedClient(speculative_timeout_seconds=0.2)
        res = await client.execute_stream(primary, secondary)
        chunks = [c async for c in res.byte_iterator]
        return res, chunks

    res, chunks = asyncio.run(run())
    assert res.winner == "hedge"
    assert res.hedged_fired is True
    assert chunks == [b"recovered"]


def test_guard_scans_and_redacts_secrets_and_pii() -> None:
    payload = {
        "messages": [
            {
                "role": "user",
                "content": (
                    "Contact alice@example.com or 415-555-0199, SSN 123-45-6789, "
                    "AWS AKIAIOSFODNN7EXAMPLE and GH ghp_1234567890abcdefghij123456."
                ),
            }
        ]
    }
    findings = scan_secrets(payload)
    kinds = {f.kind for f in findings}
    assert "aws_access_key" in kinds
    assert "github_pat" in kinds

    cleaned = sanitize_prompt_payload(payload, redact_pii_enabled=True, redact_secrets_enabled=True)
    msg = cleaned["messages"][0]["content"]
    assert "alice@example.com" not in msg
    assert "123-45-6789" not in msg
    assert "AKIAIOSFODNN7EXAMPLE" not in msg
    assert "ghp_1234567890abcdefghij123456" not in msg
    assert "[REDACTED_EMAIL]" in msg
    assert "[REDACTED_SSN]" in msg
    assert "[REDACTED_SECRET]" in msg

    # Original payload must remain unmutated
    assert "alice@example.com" in payload["messages"][0]["content"]


def test_prompt_guard_block_mode() -> None:
    guard = PromptGuard(block_on_secret=True)
    with pytest.raises(ValueError, match="aws_access_key"):
        guard.process({"prompt": "use AKIAIOSFODNN7EXAMPLE"})
    assert redact_pii("order 1234567890123456")["order"] if False else "[REDACTED_CARD]" not in redact_pii("order 1234567890123456")
    assert "[REDACTED_SECRET]" in redact_secrets("Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc1234567890")
