import test from "node:test";
import assert from "node:assert/strict";
import { createBatchIn, batchin, convertPromptToMessages } from "../dist/index.js";

test("batchin default model factory creates language model with modelId", () => {
  const model = batchin("deepseek-v4-pro");
  assert.equal(model.provider, "batchin");
  assert.equal(model.modelId, "deepseek-v4-pro");
  assert.equal(model.specificationVersion, "v1");
});

test("createBatchIn respects BATCHIN_API_BASE_URL fallback and custom settings", () => {
  const prevBase = process.env.BATCHIN_API_BASE_URL;
  process.env.BATCHIN_API_BASE_URL = "https://env.batchin.test/v1/";
  try {
    const fromEnv = createBatchIn({ apiKey: "k" })("qwen3.8-max");
    assert.equal(fromEnv.modelId, "qwen3.8-max");
  } finally {
    if (prevBase === undefined) delete process.env.BATCHIN_API_BASE_URL;
    else process.env.BATCHIN_API_BASE_URL = prevBase;
  }
});

test("convertPromptToMessages translates Vercel LanguageModelV1Prompt parts", () => {
  const msgs = convertPromptToMessages([
    { role: "system", content: "You are concise." },
    { role: "user", content: [{ type: "text", text: "CheckAAPL" }] },
    {
      role: "assistant",
      content: [{ type: "tool-call", toolCallId: "tc_1", toolName: "quote", args: { ticker: "AAPL" } }],
    },
    { role: "tool", content: [{ type: "tool-result", toolCallId: "tc_1", result: { price: 220 } }] },
  ]);
  assert.equal(msgs[0].content, "You are concise.");
  assert.equal(msgs[1].content, "CheckAAPL");
  assert.equal(msgs[2].tool_calls?.[0]?.function?.name, "quote");
  assert.equal(msgs[3].role, "tool");
  assert.equal(msgs[3].tool_call_id, "tc_1");
});

test("doGenerate parses x-vaas-record-id and Vercel prompt parts", async () => {
  const originalFetch = globalThis.fetch;
  let capturedBody = null;
  globalThis.fetch = async (url, opts) => {
    capturedBody = JSON.parse(String(opts.body));
    return new Response(
      JSON.stringify({
        id: "chatcmpl-test",
        model: "deepseek-v4-pro",
        choices: [{ message: { role: "assistant", content: "AI SDK Test OK" }, finish_reason: "stop" }],
        usage: { prompt_tokens: 10, completion_tokens: 5 },
      }),
      {
        status: 200,
        headers: {
          "content-type": "application/json",
          "x-vaas-record-id": "vaas_rec_999",
        },
      }
    );
  };

  try {
    const custom = createBatchIn({ apiKey: "test-key", baseURL: "https://api.batchin.test/v1" });
    const model = custom("deepseek-v4-pro");
    const result = await model.doGenerate({
      prompt: [{ role: "user", content: [{ type: "text", text: "test part" }] }],
    });

    assert.equal(capturedBody.messages[0].content, "test part");
    assert.equal(result.text, "AI SDK Test OK");
    assert.equal(result.finishReason, "stop");
    assert.equal(result.usage.promptTokens, 10);
    assert.equal(result.response.vaasRecordId, "vaas_rec_999");
    assert.equal(result.response.vaasReceiptId, "vaas_rec_999");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("doStream converts SSE chunks (with and without space, plus EOF flush without trailing newline)", async () => {
  const sseChunks = [
    'data:{"choices":[{"delta":{"content":"Hello"}}]}\n',
    'data: {"choices":[{"delta":{"content":" world"},"finish_reason":"stop"}],"usage":{"prompt_tokens":4,"completion_tokens":2}}',
  ];
  const mockBody = new ReadableStream({
    start(controller) {
      const enc = new TextEncoder();
      for (const c of sseChunks) controller.enqueue(enc.encode(c));
      controller.close();
    },
  });

  const provider = createBatchIn({
    apiKey: "test-key",
    fetchImpl: async () => new Response(mockBody, { status: 200, headers: { "content-type": "text/event-stream" } }),
  });

  const { stream } = await provider("glm-5.4").doStream({
    prompt: [{ role: "user", content: "hi" }],
  });

  const parts = [];
  const reader = stream.getReader();
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
  }

  assert.deepEqual(parts, [
    { type: "text-delta", textDelta: "Hello" },
    { type: "text-delta", textDelta: " world" },
    { type: "finish", finishReason: "stop", usage: { promptTokens: 4, completionTokens: 2 } },
  ]);
});
