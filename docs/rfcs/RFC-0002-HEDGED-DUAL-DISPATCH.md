# RFC-0002: Hedged Dual-Dispatch & Tail Latency Mitigation Protocol

- **RFC Number**: 0002
- **Title**: Hedged Dual-Dispatch & Tail Latency Mitigation Protocol
- **Authors**: BatchIn Architecture Working Group (`architect@batchin.tech`)
- **Status**: Implemented / Standard
- **Created**: 2026-04-02
- **Updated**: 2026-12-31

---

## 1. Abstract

LLM streaming requests occasionally suffer upper-tail Time-To-First-Token (TTFT) stalls caused by upstream queueing or transient network degradation. **RFC-0002** defines speculative TTFT stream racing, available as an open-source zero-dependency Python client in [`packages/resilience-python`](../../packages/resilience-python).

When the primary stream does not yield its first chunk within a configurable speculative timeout (`DEFAULT_SPECULATIVE_TIMEOUT_SECONDS = 1.2s`), the client dispatches a secondary hedged stream in parallel, forwards the first channel to yield a byte chunk, and deterministically cancels and closes (`aclose()`) the losing async iterator.

---

## 2. Racing State Transitions

1. Start primary `_fetch_first_chunk(primary_factory)` alongside an async timer (`speculative_timeout_seconds`).
2. **Primary Fast Path**: If the primary channel yields its first chunk before the timer fires, cancel the timer and pipe the primary iterator directly (`hedged_fired = False`, zero secondary request cost).
3. **Speculative Hedge Path**: If the timer expires first (or the primary channel errors), launch `_fetch_first_chunk(secondary_factory)` and race both tasks (`asyncio.FIRST_COMPLETED`).
4. **Winner Selection & Deterministic Cleanup**: As soon as a winner yields its first chunk, emit headers (`x-batchin-hedged-winner`, `x-batchin-hedged-fired`, `x-batchin-hedged-cancelled-loser`, `x-batchin-ttft-ms`), cancel the pending loser, and invoke `aclose()` on any already-created losing async iterator so underlying HTTP connections are not leaked.
5. **Fallback Resolution**: If one channel fails before first byte while the other is still in flight, await the remaining channel rather than failing prematurely.

---

## 3. Evaluation Guidance

Actual tail-latency gains depend on route independence, speculative timeout selection, and concurrency. Benchmark P50 / P90 / P99 TTFT directly against your own provider endpoints with single-route dispatch versus `HedgedClient` before enabling speculative hedging on paid token routes, since overlapping in-flight requests may incur provider tokens before cancellation completes.
