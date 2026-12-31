"""Zero-dependency thread-safe local session USD and token budget guard."""

from __future__ import annotations

import json
import math
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_MICROS_PER_USD = 1_000_000


class BudgetExceededError(RuntimeError):
    """Raised when an operation or accumulated session usage exceeds a budget cap."""

    def __init__(self, metric: str, limit: float | int, attempted: float | int, message: str) -> None:
        super().__init__(message)
        self.metric = metric
        self.limit = limit
        self.attempted = attempted


@dataclass(frozen=True)
class BudgetStatus:
    """Snapshot of session spend, token consumption, and remaining caps."""

    spent_usd: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    requests: int
    max_usd: float | None
    max_tokens: int | None
    max_requests: int | None
    remaining_usd: float | None
    remaining_tokens: int | None
    remaining_requests: int | None
    warning_triggered: bool


def estimate_tokens(text_or_messages: str | Sequence[Mapping[str, Any]]) -> int:
    """Conservative stdlib-only token estimate for plain text or OpenAI message lists."""
    if isinstance(text_or_messages, str):
        if not text_or_messages:
            return 0
        utf8_len = len(text_or_messages.encode("utf-8"))
        return max(1, math.ceil(utf8_len / 3.5))

    total = 3  # Conversation priming overhead
    for msg in text_or_messages:
        total += 4
        if isinstance(msg, Mapping):
            content = msg.get("content")
            if isinstance(content, str):
                total += estimate_tokens(content)
            elif content is not None:
                total += estimate_tokens(json.dumps(content, ensure_ascii=False, separators=(",", ":")))
            role = msg.get("role")
            if isinstance(role, str) and role:
                total += 1
        else:
            total += estimate_tokens(str(msg))
    return total


class SessionBudgetGuard:
    """Thread-safe USD, token, and request budget cap tracker for autonomous agents."""

    def __init__(
        self,
        *,
        max_usd: float | None = None,
        max_tokens: int | None = None,
        max_requests: int | None = None,
        warn_ratio: float = 0.8,
    ) -> None:
        if max_usd is not None and max_usd < 0:
            raise ValueError("max_usd must be non-negative")
        if max_tokens is not None and max_tokens < 0:
            raise ValueError("max_tokens must be non-negative")
        if max_requests is not None and max_requests < 0:
            raise ValueError("max_requests must be non-negative")
        if not (0.0 < warn_ratio <= 1.0):
            raise ValueError("warn_ratio must be in (0.0, 1.0]")

        self._lock = threading.Lock()
        self._max_micros: int | None = round(max_usd * _MICROS_PER_USD) if max_usd is not None else None
        self._max_tokens = int(max_tokens) if max_tokens is not None else None
        self._max_requests = int(max_requests) if max_requests is not None else None
        self._warn_ratio = float(warn_ratio)

        self._spent_micros = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._requests = 0

    def _build_status_locked(self) -> BudgetStatus:
        spent_usd = round(self._spent_micros / _MICROS_PER_USD, 6)
        max_usd = round(self._max_micros / _MICROS_PER_USD, 6) if self._max_micros is not None else None
        total_tokens = self._prompt_tokens + self._completion_tokens

        rem_usd = (
            round(max(0, self._max_micros - self._spent_micros) / _MICROS_PER_USD, 6)
            if self._max_micros is not None
            else None
        )
        rem_tokens = max(0, self._max_tokens - total_tokens) if self._max_tokens is not None else None
        rem_requests = max(0, self._max_requests - self._requests) if self._max_requests is not None else None

        warn = False
        if self._max_micros is not None and self._max_micros > 0:
            warn = warn or (self._spent_micros / self._max_micros) >= self._warn_ratio
        if self._max_tokens is not None and self._max_tokens > 0:
            warn = warn or (total_tokens / self._max_tokens) >= self._warn_ratio
        if self._max_requests is not None and self._max_requests > 0:
            warn = warn or (self._requests / self._max_requests) >= self._warn_ratio

        return BudgetStatus(
            spent_usd=spent_usd,
            prompt_tokens=self._prompt_tokens,
            completion_tokens=self._completion_tokens,
            total_tokens=total_tokens,
            requests=self._requests,
            max_usd=max_usd,
            max_tokens=self._max_tokens,
            max_requests=self._max_requests,
            remaining_usd=rem_usd,
            remaining_tokens=rem_tokens,
            remaining_requests=rem_requests,
            warning_triggered=warn,
        )

    def _validate_delta_locked(self, add_micros: int, add_tokens: int, add_requests: int) -> None:
        if self._max_micros is not None and (self._spent_micros + add_micros) > self._max_micros:
            max_usd = round(self._max_micros / _MICROS_PER_USD, 6)
            attempted_usd = round((self._spent_micros + add_micros) / _MICROS_PER_USD, 6)
            raise BudgetExceededError(
                "usd",
                max_usd,
                attempted_usd,
                f"Session USD budget exceeded: attempted ${attempted_usd:.6f} > limit ${max_usd:.6f}",
            )
        total_tokens = self._prompt_tokens + self._completion_tokens
        if self._max_tokens is not None and (total_tokens + add_tokens) > self._max_tokens:
            attempted_tokens = total_tokens + add_tokens
            raise BudgetExceededError(
                "tokens",
                self._max_tokens,
                attempted_tokens,
                f"Session token budget exceeded: attempted {attempted_tokens} > limit {self._max_tokens}",
            )
        if self._max_requests is not None and (self._requests + add_requests) > self._max_requests:
            attempted_reqs = self._requests + add_requests
            raise BudgetExceededError(
                "requests",
                self._max_requests,
                attempted_reqs,
                f"Session request budget exceeded: attempted {attempted_reqs} > limit {self._max_requests}",
            )

    def status(self) -> BudgetStatus:
        """Return a thread-safe snapshot of current session budget status."""
        with self._lock:
            return self._build_status_locked()

    def check_affordability(
        self,
        *,
        estimated_usd: float = 0.0,
        estimated_tokens: int = 0,
        requests: int = 1,
    ) -> BudgetStatus:
        """Pre-flight check that estimated incremental spend fits within configured caps."""
        if estimated_usd < 0 or estimated_tokens < 0 or requests < 0:
            raise ValueError("estimated_usd, estimated_tokens, and requests must be non-negative")
        add_micros = round(estimated_usd * _MICROS_PER_USD)
        with self._lock:
            self._validate_delta_locked(add_micros, int(estimated_tokens), int(requests))
            return self._build_status_locked()

    def record_usage(
        self,
        *,
        cost_usd: float = 0.0,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        requests: int = 1,
        enforce: bool = True,
    ) -> BudgetStatus:
        """Record request usage, rejecting before mutation when enforce=True and cap is exceeded."""
        if cost_usd < 0 or prompt_tokens < 0 or completion_tokens < 0 or requests < 0:
            raise ValueError("usage metrics must be non-negative")
        add_micros = round(cost_usd * _MICROS_PER_USD)
        add_tokens = int(prompt_tokens) + int(completion_tokens)
        add_reqs = int(requests)
        with self._lock:
            if enforce:
                self._validate_delta_locked(add_micros, add_tokens, add_reqs)
            self._spent_micros += add_micros
            self._prompt_tokens += int(prompt_tokens)
            self._completion_tokens += int(completion_tokens)
            self._requests += add_reqs
            return self._build_status_locked()

    def reset(self) -> None:
        """Reset accumulated counters to zero while keeping configured caps."""
        with self._lock:
            self._spent_micros = 0
            self._prompt_tokens = 0
            self._completion_tokens = 0
            self._requests = 0
