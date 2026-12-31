"""Zero-dependency parser for splitting <think>...</think> reasoning traces from answers."""

from __future__ import annotations

from dataclasses import dataclass

_OPEN_TAG = "<think>"
_CLOSE_TAG = "</think>"


@dataclass(frozen=True)
class ReasoningSplit:
    """Separated reasoning trace and user-facing answer text."""

    reasoning: str
    answer: str


def _longest_tag_prefix(tail: str, tag: str) -> int:
    """Return length of the longest non-empty suffix of tail matching a prefix of tag."""
    max_len = min(len(tail), len(tag) - 1)
    lower_tail = tail.lower()
    for length in range(max_len, 0, -1):
        if tag.startswith(lower_tail[-length:]):
            return length
    return 0


def _merge_reasoning(inline_parts: list[str], reasoning_content: str | None) -> str:
    merged: list[str] = []
    if isinstance(reasoning_content, str):
        cleaned = reasoning_content.strip()
        if cleaned:
            merged.append(cleaned)
    for part in inline_parts:
        cleaned = part.strip()
        if cleaned and cleaned not in merged:
            merged.append(cleaned)
    return "\n\n".join(merged)


def split_reasoning(text: str, reasoning_content: str | None = None) -> ReasoningSplit:
    """Split complete or unclosed <think>...</think> blocks from final answer text.

    Args:
        text: Assistant content text that may contain inline <think> tags.
        reasoning_content: Optional structured reasoning string returned separately by the API.
    """
    if not text:
        return ReasoningSplit(
            reasoning=_merge_reasoning([], reasoning_content),
            answer="",
        )

    lower = text.lower()
    pos = 0
    in_think = False
    reasoning_parts: list[str] = []
    answer_parts: list[str] = []

    while pos < len(text):
        if not in_think:
            idx = lower.find(_OPEN_TAG, pos)
            if idx == -1:
                answer_parts.append(text[pos:])
                break
            if idx > pos:
                answer_parts.append(text[pos:idx])
            pos = idx + len(_OPEN_TAG)
            in_think = True
        else:
            idx = lower.find(_CLOSE_TAG, pos)
            if idx == -1:
                reasoning_parts.append(text[pos:])
                break
            if idx > pos:
                reasoning_parts.append(text[pos:idx])
            pos = idx + len(_CLOSE_TAG)
            in_think = False

    answer = "".join(answer_parts).strip()
    reasoning = _merge_reasoning(reasoning_parts, reasoning_content)
    return ReasoningSplit(reasoning=reasoning, answer=answer)


class ReasoningStreamParser:
    """Stateful incremental parser handling <think>...</think> tags across stream chunks."""

    def __init__(self) -> None:
        self._in_think = False
        self._pending = ""
        self._inline_reasoning: list[str] = []
        self._api_reasoning: list[str] = []
        self._answer_parts: list[str] = []
        self._flushed = False

    def feed(
        self,
        delta: str = "",
        reasoning_delta: str | None = None,
    ) -> tuple[str, str]:
        """Consume a streaming chunk and return newly finalized (reasoning_delta, answer_delta)."""
        if self._flushed:
            raise RuntimeError("ReasoningStreamParser cannot accept chunks after flush()")

        r_out: list[str] = []
        a_out: list[str] = []

        if reasoning_delta:
            self._api_reasoning.append(reasoning_delta)
            r_out.append(reasoning_delta)

        if delta:
            buf = self._pending + delta
            self._pending = ""
            lower = buf.lower()
            pos = 0

            while pos < len(buf):
                tag = _CLOSE_TAG if self._in_think else _OPEN_TAG
                idx = lower.find(tag, pos)
                if idx != -1:
                    segment = buf[pos:idx]
                    if segment:
                        if self._in_think:
                            self._inline_reasoning.append(segment)
                            r_out.append(segment)
                        else:
                            self._answer_parts.append(segment)
                            a_out.append(segment)
                    pos = idx + len(tag)
                    self._in_think = not self._in_think
                else:
                    rest = buf[pos:]
                    prefix_len = _longest_tag_prefix(rest, tag)
                    emit = rest[:-prefix_len] if prefix_len > 0 else rest
                    self._pending = rest[len(rest) - prefix_len :] if prefix_len > 0 else ""
                    if emit:
                        if self._in_think:
                            self._inline_reasoning.append(emit)
                            r_out.append(emit)
                        else:
                            self._answer_parts.append(emit)
                            a_out.append(emit)
                    break

        return "".join(r_out), "".join(a_out)

    def flush(self) -> tuple[str, str]:
        """Drain any buffered partial tag tail at end of stream and return final delta."""
        if self._flushed:
            return "", ""
        self._flushed = True
        tail = self._pending
        self._pending = ""
        if not tail:
            return "", ""
        if self._in_think:
            self._inline_reasoning.append(tail)
            return tail, ""
        self._answer_parts.append(tail)
        return "", tail

    @property
    def result(self) -> ReasoningSplit:
        """Return accumulated separated reasoning and answer strings."""
        inline_text = "".join(self._inline_reasoning).strip()
        api_text = "".join(self._api_reasoning).strip()
        parts: list[str] = []
        if api_text:
            parts.append(api_text)
        if inline_text and inline_text not in parts:
            parts.append(inline_text)
        return ReasoningSplit(
            reasoning="\n\n".join(parts),
            answer="".join(self._answer_parts).strip(),
        )
