"""RFC-0002 Hedged Requests / Speculative TTFT Racing Client.

Dispatches a streaming request to a primary upstream channel. If the primary
fails to yield its first chunk within a speculative TTFT timeout window
(default 1,200 ms), it asynchronously fires a secondary hedged request to an
alternate endpoint/provider.

As soon as either channel yields its first streaming chunk:
1. The winning channel's stream is piped to the caller.
2. The slower losing channel is immediately cancelled to free upstream compute
   and connection resources.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, AsyncIterator, Awaitable, Callable

logger = logging.getLogger(__name__)

DEFAULT_SPECULATIVE_TIMEOUT_SECONDS: float = 1.2


class HedgeWinner(str, Enum):
    PRIMARY = "primary"
    HEDGE = "hedge"


@dataclass(frozen=True, slots=True)
class HedgedStreamResult:
    backend_url: str
    headers: dict[str, str]
    byte_iterator: AsyncIterator[bytes]
    winner: str
    hedged_fired: bool
    ttft_ms: float
    primary_latency_ms: float
    hedge_latency_ms: float | None
    cancelled_loser: bool
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("byte_iterator", None)
        return d


StreamFactory = Callable[[], Awaitable[tuple[str, dict[str, str], AsyncIterator[bytes]]]]


async def _fetch_first_chunk(
    factory: StreamFactory,
    channel_name: str,
) -> tuple[str, dict[str, str], bytes, AsyncIterator[bytes], float]:
    """Execute stream factory and fetch exactly the first chunk to measure TTFT."""
    start_mono = time.monotonic()
    iterator: AsyncIterator[bytes] | None = None

    try:
        backend_url, headers, raw_iterator = await factory()
        iterator = aiter(raw_iterator) if not hasattr(raw_iterator, "__anext__") else raw_iterator
        first_chunk = await anext(iterator)
        latency_ms = max(0.0, (time.monotonic() - start_mono) * 1000)
        return backend_url, headers, first_chunk, iterator, latency_ms
    except asyncio.CancelledError:
        logger.debug("Channel '%s' cancelled while waiting for TTFT", channel_name)
        if iterator is not None and hasattr(iterator, "aclose"):
            try:
                await iterator.aclose()
            except Exception:
                pass
        raise
    except Exception as exc:
        logger.debug("Channel '%s' failed before TTFT: %s", channel_name, exc)
        if iterator is not None and hasattr(iterator, "aclose"):
            try:
                await iterator.aclose()
            except Exception:
                pass
        raise


async def _close_losing_task(task: asyncio.Task[Any]) -> None:
    """Cancel a still-pending task and deterministically aclose() any already-opened losing iterator."""
    if not task.done():
        task.cancel()
        try:
            _, _, _, loser_iter, _ = await task
            if hasattr(loser_iter, "aclose"):
                await loser_iter.aclose()
        except (asyncio.CancelledError, Exception):
            pass
        return
    if not task.cancelled() and not task.exception():
        try:
            _, _, _, loser_iter, _ = task.result()
            if hasattr(loser_iter, "aclose"):
                await loser_iter.aclose()
        except Exception:
            pass


async def _piped_stream(
    first_chunk: bytes,
    stream_iter: AsyncIterator[bytes],
) -> AsyncIterator[bytes]:
    """Pipe the winning first chunk followed by all remaining chunks, guaranteeing cleanup."""
    try:
        yield first_chunk
        async for chunk in stream_iter:
            yield chunk
    finally:
        if hasattr(stream_iter, "aclose"):
            try:
                await stream_iter.aclose()
            except Exception:
                pass


async def race_hedged_streams(
    primary_factory: StreamFactory,
    secondary_factory: StreamFactory,
    *,
    speculative_timeout_seconds: float = DEFAULT_SPECULATIVE_TIMEOUT_SECONDS,
    cancel_loser: bool = True,
) -> HedgedStreamResult:
    """Race primary and secondary streams with speculative TTFT hedging."""
    overall_start_mono = time.monotonic()

    primary_task = asyncio.create_task(
        _fetch_first_chunk(primary_factory, "primary"),
        name="hedged_primary_ttft",
    )
    timer_task = asyncio.create_task(
        asyncio.sleep(max(0.005, speculative_timeout_seconds)),
        name="hedged_speculative_timer",
    )

    hedged_task: asyncio.Task[tuple[str, dict[str, str], bytes, AsyncIterator[bytes], float]] | None = None
    hedged_fired = False
    cancelled_loser = False
    primary_latency_ms = 0.0
    hedge_latency_ms: float | None = None

    done, _ = await asyncio.wait([primary_task, timer_task], return_when=asyncio.FIRST_COMPLETED)

    if primary_task in done:
        timer_task.cancel()
        try:
            await timer_task
        except asyncio.CancelledError:
            pass

        if not primary_task.exception():
            backend_url, headers, first_chunk, iterator, primary_latency_ms = primary_task.result()
            winner = HedgeWinner.PRIMARY.value
            ttft_ms = primary_latency_ms
        else:
            primary_exc = primary_task.exception()
            hedged_fired = True
            try:
                backend_url, headers, first_chunk, iterator, hedge_latency_ms = await _fetch_first_chunk(
                    secondary_factory, "hedge"
                )
                winner = HedgeWinner.HEDGE.value
                ttft_ms = max(0.0, (time.monotonic() - overall_start_mono) * 1000)
            except Exception as secondary_exc:
                raise primary_exc or secondary_exc
    else:
        hedged_fired = True
        hedged_task = asyncio.create_task(
            _fetch_first_chunk(secondary_factory, "hedge"),
            name="hedged_secondary_ttft",
        )
        done_race, _ = await asyncio.wait(
            [primary_task, hedged_task],
            return_when=asyncio.FIRST_COMPLETED,
        )

        if primary_task in done_race and not primary_task.exception():
            winner = HedgeWinner.PRIMARY.value
            backend_url, headers, first_chunk, iterator, primary_latency_ms = primary_task.result()
            ttft_ms = primary_latency_ms
            if cancel_loser:
                await _close_losing_task(hedged_task)
                cancelled_loser = True
        elif hedged_task in done_race and not hedged_task.exception():
            winner = HedgeWinner.HEDGE.value
            backend_url, headers, first_chunk, iterator, hedge_latency_ms = hedged_task.result()
            ttft_ms = max(0.0, (time.monotonic() - overall_start_mono) * 1000)
            if cancel_loser:
                await _close_losing_task(primary_task)
                cancelled_loser = True
        else:
            failed_task = primary_task if primary_task in done_race else hedged_task
            remaining_task = hedged_task if primary_task in done_race else primary_task
            try:
                backend_url, headers, first_chunk, iterator, latency_ms = await remaining_task
                if remaining_task is primary_task:
                    winner = HedgeWinner.PRIMARY.value
                    primary_latency_ms = latency_ms
                else:
                    winner = HedgeWinner.HEDGE.value
                    hedge_latency_ms = latency_ms
                ttft_ms = max(0.0, (time.monotonic() - overall_start_mono) * 1000)
            except Exception as remaining_exc:
                raise failed_task.exception() or remaining_exc

    augmented_headers = dict(headers)
    augmented_headers["x-batchin-hedged-winner"] = winner
    augmented_headers["x-batchin-hedged-fired"] = "true" if hedged_fired else "false"
    augmented_headers["x-batchin-hedged-cancelled-loser"] = "true" if cancelled_loser else "false"
    augmented_headers["x-batchin-ttft-ms"] = str(round(ttft_ms, 2))

    return HedgedStreamResult(
        backend_url=backend_url,
        headers=augmented_headers,
        byte_iterator=_piped_stream(first_chunk, iterator),
        winner=winner,
        hedged_fired=hedged_fired,
        ttft_ms=round(ttft_ms, 2),
        primary_latency_ms=round(primary_latency_ms, 2),
        hedge_latency_ms=round(hedge_latency_ms, 2) if hedge_latency_ms is not None else None,
        cancelled_loser=cancelled_loser,
        metadata={
            "winner": winner,
            "hedged_fired": hedged_fired,
            "speculative_timeout_seconds": speculative_timeout_seconds,
            "ttft_ms": round(ttft_ms, 2),
            "cancelled_loser": cancelled_loser,
        },
    )


class HedgedClient:
    """Provider-agnostic racing client for speculative TTFT hedging."""

    def __init__(
        self,
        speculative_timeout_seconds: float = DEFAULT_SPECULATIVE_TIMEOUT_SECONDS,
        cancel_loser: bool = True,
    ) -> None:
        self.speculative_timeout_seconds = speculative_timeout_seconds
        self.cancel_loser = cancel_loser

    async def execute_stream(
        self,
        primary_factory: StreamFactory,
        secondary_factory: StreamFactory,
        *,
        timeout_seconds: float | None = None,
    ) -> HedgedStreamResult:
        return await race_hedged_streams(
            primary_factory,
            secondary_factory,
            speculative_timeout_seconds=(
                self.speculative_timeout_seconds if timeout_seconds is None else timeout_seconds
            ),
            cancel_loser=self.cancel_loser,
        )
