from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from batchin import AsyncBatchIn, AuthenticationError, BatchIn, BatchInError, ChatBatchIn, RateLimitError


def test_batchin_client_init():
    client = BatchIn(api_key="test-key-abc", base_url="https://api.batchin.tech/v1/")
    assert client.base_url == "https://api.batchin.tech/v1"
    assert client.api_key == "test-key-abc"
    client.close()


def test_async_batchin_client_init():
    client = AsyncBatchIn(api_key="test-key-xyz")
    assert client.base_url == "https://api.batchin.tech/v1"
    assert client.api_key == "test-key-xyz"


def test_error_hierarchy():
    auth_err = AuthenticationError("Auth failed", 401)
    assert isinstance(auth_err, BatchInError)
    assert auth_err.status_code == 401

    rate_err = RateLimitError("Rate limited", 429)
    assert isinstance(rate_err, BatchInError)
    assert rate_err.status_code == 429


def test_vaas_and_usage_url_encode_paths():
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.raw_path.decode("ascii"))
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    with BatchIn(api_key="k", transport=transport) as client:
        client.vaas.get_receipt("rec/with spaces?a=1")
        client.usage.get("summary/daily")

    assert seen_paths == [
        "/v1/audit/rec%2Fwith%20spaces%3Fa%3D1/receipt",
        "/v1/usage/summary%2Fdaily",
    ]


def test_streaming_sse_parses_with_or_without_space_and_raises_typed_errors():
    sse_body = (
        'data:{"choices":[{"delta":{"content":"Hi"}}]}\n'
        'data: {"choices":[{"delta":{"content":"!"}}]}\n'
        "data:[DONE]\n"
    )
    ok_transport = httpx.MockTransport(
        lambda req: httpx.Response(200, text=sse_body, headers={"content-type": "text/event-stream"})
    )
    with BatchIn(api_key="k", transport=ok_transport) as client:
        chunks = list(
            client.chat.completions.create(
                model="deepseek-v4.1-flash",
                messages=[{"role": "user", "content": "hi"}],
                stream=True,
            )
        )
    assert [c["choices"][0]["delta"]["content"] for c in chunks] == ["Hi", "!"]

    unauth_transport = httpx.MockTransport(lambda req: httpx.Response(401, json={"error": "bad key"}))
    with BatchIn(api_key="bad", transport=unauth_transport) as client:
        with pytest.raises(AuthenticationError):
            list(client.chat.completions.create(model="glm-5.4", messages=[{"role": "user", "content": "x"}], stream=True))

    async def check_async_rate_limit():
        rl_transport = httpx.MockTransport(lambda req: httpx.Response(429, json={"error": "slow down"}))
        async with AsyncBatchIn(api_key="k", transport=rl_transport) as aclient:
            stream = await aclient.chat.completions.create(
                model="glm-5.4",
                messages=[{"role": "user", "content": "x"}],
                stream=True,
            )
            with pytest.raises(RateLimitError):
                async for _ in stream:
                    pass

    asyncio.run(check_async_rate_limit())


def test_chat_batchin_adapter_invoke_and_stream(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body.get("stream"):
            return httpx.Response(
                200,
                text='data:{"choices":[{"delta":{"content":"Hel"}}]}\ndata: {"choices":[{"delta":{"content":"lo"}}]}\ndata:[DONE]\n',
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-mock",
                "model": "deepseek-v4-pro",
                "choices": [{"message": {"content": "Adapter works!"}}],
            },
        )

    transport = httpx.MockTransport(handler)
    model = ChatBatchIn(model="deepseek-v4-pro", api_key="mock-key")
    model.client = BatchIn(api_key="mock-key", transport=transport)

    res = model.invoke("Say hello")
    assert res.content == "Adapter works!"
    assert res.response_metadata["model"] == "deepseek-v4-pro"

    streamed = "".join(part.content for part in model.stream("Say hello"))
    assert streamed == "Hello"
