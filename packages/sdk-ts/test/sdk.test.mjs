import test from "node:test";
import assert from "node:assert/strict";
import { BatchIn, BatchInError, formatGenAiSpanAttributes } from "../dist/index.js";

test("BatchIn initialization with custom apiKey and baseUrl", () => {
  const client = new BatchIn({
    apiKey: "test-key-123",
    baseUrl: "https://custom.batchin.tech/v1/",
  });
  assert.equal(client.baseUrl, "https://custom.batchin.tech/v1");
});

test("BatchIn should throw BatchInError on non-ok HTTP responses", async () => {
  const mockFetch = async () => ({
    ok: false,
    status: 401,
    text: async () => JSON.stringify({ error: "Invalid API Key" }),
  });

  const client = new BatchIn({
    apiKey: "bad-key",
    fetchImpl: mockFetch,
  });

  await assert.rejects(
    async () => {
      await client.chat.completions.create({
        model: "deepseek-v4-pro",
        messages: [{ role: "user", content: "hi" }],
      });
    },
    (err) => {
      assert.ok(err instanceof BatchInError);
      assert.equal(err.status, 401);
      return true;
    }
  );
});

test("BatchIn chat completion parses successful response", async () => {
  const mockPayload = {
    id: "chatcmpl-test",
    object: "chat.completion",
    created: 1234567890,
    model: "qwen3.8-max",
    choices: [
      {
        index: 0,
        message: { role: "assistant", content: "Hello from BatchIn!" },
        finish_reason: "stop",
      },
    ],
  };

  const mockFetch = async (url, init) => {
    assert.ok(url.endsWith("/chat/completions"));
    assert.equal(init.method, "POST");
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify(mockPayload),
    };
  };

  const client = new BatchIn({
    apiKey: "valid-key",
    fetchImpl: mockFetch,
  });

  const res = await client.chat.completions.create({
    model: "qwen3.8-max",
    messages: [{ role: "user", content: "Hello" }],
  });

  assert.equal(res.id, "chatcmpl-test");
  assert.equal(res.choices[0].message.content, "Hello from BatchIn!");
});

test("BatchIn SSE streaming handles data: without space, EOF flush without trailing newline, and non-ok errors", async () => {
  const streamBody = new ReadableStream({
    start(controller) {
      const enc = new TextEncoder();
      controller.enqueue(enc.encode('data:{"id":"c1","object":"chat.completion.chunk","created":1,"model":"glm-5.4","choices":[{"index":0,"delta":{"content":"A"},"finish_reason":null}]}\n'));
      controller.enqueue(enc.encode('data: {"id":"c2","object":"chat.completion.chunk","created":2,"model":"glm-5.4","choices":[{"index":0,"delta":{"content":"B"},"finish_reason":"stop"}]}'));
      controller.close();
    },
  });

  const client = new BatchIn({
    apiKey: "valid-key",
    timeout: 5000,
    fetchImpl: async (_url, init) => {
      assert.ok(init.signal instanceof AbortSignal);
      return new Response(streamBody, { status: 200, headers: { "content-type": "text/event-stream" } });
    },
  });

  const parts = [];
  for await (const chunk of await client.chat.completions.create({
    model: "glm-5.4",
    messages: [{ role: "user", content: "hi" }],
    stream: true,
  })) {
    parts.push(chunk.choices[0]?.delta?.content ?? "");
  }
  assert.deepEqual(parts, ["A", "B"]);

  const errClient = new BatchIn({
    apiKey: "bad",
    fetchImpl: async () => new Response("Unauthorized", { status: 401 }),
  });
  await assert.rejects(
    async () => {
      for await (const _ of await errClient.chat.completions.create({
        model: "glm-5.4",
        messages: [{ role: "user", content: "hi" }],
        stream: true,
      })) {
        // noop
      }
    },
    (err) => err instanceof BatchInError && err.status === 401
  );
});

test("formatGenAiSpanAttributes formats CNCF standard attributes", () => {
  const attrs = formatGenAiSpanAttributes(
    "deepseek-v4-pro",
    {
      prompt_tokens: 15,
      completion_tokens: 30,
      total_tokens: 45,
    },
    "rec_12345"
  );

  assert.equal(attrs["gen_ai.system"], "batchin");
  assert.equal(attrs["gen_ai.request.model"], "deepseek-v4-pro");
  assert.equal(attrs["gen_ai.usage.prompt_tokens"], 15);
  assert.equal(attrs["vaas.receipt_id"], "rec_12345");
});
