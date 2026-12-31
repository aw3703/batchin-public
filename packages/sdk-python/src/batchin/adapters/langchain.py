"""
BatchIn LangChain Adapter
Enables one-line integration with LangChain and LangGraph for BatchIn's authenticated API.
"""
from __future__ import annotations

from typing import Any, Dict, Iterator, List, Optional
from batchin.client import BatchIn


class BatchInAIMessage:
    def __init__(self, text: str, raw: Dict[str, Any]) -> None:
        self.content = text
        self.response_metadata = {
            "model": raw.get("model", ""),
            "id": raw.get("id", ""),
            "usage": raw.get("usage", {}),
            "vaas_record_id": raw.get("vaas_record_id"),
        }

    def __repr__(self) -> str:
        return f"BatchInAIMessage(content={self.content!r})"


class ChatBatchIn:
    """
    Lightweight LangChain-compatible Chat Model for BatchIn.
    Supports invoke(), stream(), and dictionary/string prompt passing.
    """

    def __init__(
        self,
        model: str = "deepseek-v4-pro",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs: Any,
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.client = BatchIn(api_key=api_key, base_url=base_url)
        self.extra_kwargs = kwargs

    def _build_payload(self, input_data: Any, **kwargs: Any) -> Dict[str, Any]:
        messages: List[Dict[str, str]] = []
        if isinstance(input_data, str):
            messages = [{"role": "user", "content": input_data}]
        elif isinstance(input_data, list):
            for item in input_data:
                if hasattr(item, "content"):
                    role = getattr(item, "type", "user")
                    if role == "human":
                        role = "user"
                    elif role == "ai":
                        role = "assistant"
                    messages.append({"role": role, "content": str(item.content)})
                elif isinstance(item, dict):
                    messages.append(item)
        elif isinstance(input_data, dict):
            messages = [input_data]
        else:
            messages = [{"role": "user", "content": str(input_data)}]

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            **self.extra_kwargs,
            **kwargs,
        }
        if self.temperature is not None and "temperature" not in payload:
            payload["temperature"] = self.temperature
        return payload

    def invoke(self, input_data: Any, **kwargs: Any) -> BatchInAIMessage:
        payload = self._build_payload(input_data, **kwargs)
        payload["stream"] = False
        res = self.client.chat.completions.create(**payload)
        assert isinstance(res, dict)
        content = res.get("choices", [{}])[0].get("message", {}).get("content", "")
        return BatchInAIMessage(content, res)

    def stream(self, input_data: Any, **kwargs: Any) -> Iterator[BatchInAIMessage]:
        payload = self._build_payload(input_data, **kwargs)
        payload["stream"] = True
        chunks = self.client.chat.completions.create(**payload)
        for chunk in chunks:
            delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
            if delta:
                yield BatchInAIMessage(delta, chunk)
