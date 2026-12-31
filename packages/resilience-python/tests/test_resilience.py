from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from batchin_resilience import (  # noqa: E402
    BudgetExceededError,
    HedgedClient,
    PromptGuard,
    ReasoningStreamParser,
    SessionBudgetGuard,
    estimate_tokens,
    redact_pii,
    redact_secrets,
    sanitize_prompt_payload,
    scan_secrets,
    split_reasoning,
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
    order_clean = redact_pii("order 1234567890123456")
    assert "[REDACTED_CARD]" not in order_clean
    assert "[REDACTED_PHONE]" not in order_clean
    assert "[REDACTED_SECRET]" in redact_secrets("Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc1234567890")


def test_phone_redaction_ignores_timestamps_dates_and_ipv4() -> None:
    text = (
        "ts=1735593339 date=2026-12-30 21:02:00 ip=192.168.1.100 "
        "call +1-415-555-0199 or (415) 555-0188"
    )
    cleaned = redact_pii(text)
    assert "1735593339" in cleaned
    assert "2026-12-30 21:02:00" in cleaned
    assert "192.168.1.100" in cleaned
    assert "415-555-0199" not in cleaned
    assert "555-0188" not in cleaned
    assert cleaned.count("[REDACTED_PHONE]") == 2


def test_hedged_race_closes_already_completed_loser_iterator() -> None:
    closed: list[str] = []

    class TrackingStream:
        def __init__(self, label: str, first_delay: float) -> None:
            self.label = label
            self.first_delay = first_delay
            self.step = 0

        def __aiter__(self):
            return self

        async def __anext__(self) -> bytes:
            if self.step == 0:
                await asyncio.sleep(self.first_delay)
                self.step += 1
                return f"{self.label}-1".encode()
            if self.step == 1:
                await asyncio.sleep(0.05)
                self.step += 1
                return f"{self.label}-2".encode()
            raise StopAsyncIteration

        async def aclose(self) -> None:
            closed.append(self.label)

    async def primary():
        return "https://p.example", {}, TrackingStream("primary", 0.04)

    async def secondary():
        return "https://s.example", {}, TrackingStream("hedge", 0.01)

    async def run():
        client = HedgedClient(speculative_timeout_seconds=0.01, cancel_loser=True)
        res = await client.execute_stream(primary, secondary)
        chunks = [c async for c in res.byte_iterator]
        return res, chunks

    res, chunks = asyncio.run(run())
    assert res.winner == "hedge"
    assert chunks == [b"hedge-1", b"hedge-2"]
    assert "hedge" in closed
    assert "primary" in closed


def test_split_reasoning_handles_closed_unclosed_and_api_field() -> None:
    closed = split_reasoning("<think>Plan step 1\nPlan step 2</think>\nFinal answer")
    assert closed.reasoning == "Plan step 1\nPlan step 2"
    assert closed.answer == "Final answer"

    unclosed = split_reasoning("<think>Streaming draft without close yet")
    assert unclosed.reasoning == "Streaming draft without close yet"
    assert unclosed.answer == ""

    merged = split_reasoning("<think>Inline trace</think>Done", reasoning_content="Structured API trace")
    assert "Structured API trace" in merged.reasoning
    assert "Inline trace" in merged.reasoning
    assert merged.answer == "Done"


def test_reasoning_stream_parser_handles_split_tag_boundaries() -> None:
    parser = ReasoningStreamParser()
    chunks = ["<th", "ink>Check x < y & ", "solve</thi", "nk>Result ", "42"]
    r_chunks: list[str] = []
    a_chunks: list[str] = []
    for ch in chunks:
        r, a = parser.feed(ch)
        r_chunks.append(r)
        a_chunks.append(a)
    r_tail, a_tail = parser.flush()
    r_chunks.append(r_tail)
    a_chunks.append(a_tail)

    assert "".join(r_chunks) == "Check x < y & solve"
    assert "".join(a_chunks) == "Result 42"
    assert parser.result.reasoning == "Check x < y & solve"
    assert parser.result.answer == "Result 42"


def test_session_budget_guard_caps_and_thread_safety() -> None:
    import concurrent.futures

    tok_est = estimate_tokens([{"role": "user", "content": "Hello BatchIn resilient budget guard"}])
    assert tok_est > 5

    guard = SessionBudgetGuard(max_usd=0.05, max_tokens=1000, max_requests=3, warn_ratio=0.8)
    s1 = guard.record_usage(cost_usd=0.02, prompt_tokens=300, completion_tokens=100)
    assert s1.spent_usd == 0.02
    assert s1.remaining_usd == 0.03
    assert s1.warning_triggered is False

    s2 = guard.record_usage(cost_usd=0.021, prompt_tokens=300, completion_tokens=100)
    assert s2.warning_triggered is True

    with pytest.raises(BudgetExceededError) as exc_info:
        guard.check_affordability(estimated_usd=0.02, estimated_tokens=50)
    assert exc_info.value.metric == "usd"

    with pytest.raises(BudgetExceededError) as req_exc:
        guard.record_usage(cost_usd=0.001, prompt_tokens=50, completion_tokens=50, requests=2)
    assert req_exc.value.metric == "requests"
    assert guard.status().requests == 2

    guard.record_usage(cost_usd=0.02, prompt_tokens=500, completion_tokens=0, requests=1, enforce=False)
    assert guard.status().requests == 3

    concurrent_guard = SessionBudgetGuard(max_usd=10.0, max_tokens=100_000, max_requests=100)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = [
            pool.submit(concurrent_guard.record_usage, cost_usd=0.001, prompt_tokens=10, completion_tokens=5)
            for _ in range(40)
        ]
        for fut in futures:
            fut.result()
    snap = concurrent_guard.status()
    assert snap.requests == 40
    assert snap.total_tokens == 600
    assert snap.spent_usd == 0.04
