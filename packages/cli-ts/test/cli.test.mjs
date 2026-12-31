import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { fileURLToPath } from "node:url";
import { createServer } from "node:http";
import { generateEd25519KeyPair, signBundle } from "../../vaas-sdk-ts/dist/client.js";

const execFileAsync = promisify(execFile);
const cliPath = fileURLToPath(new URL("../dist/cli.js", import.meta.url));

test("CLI --help outputs usage information", async () => {
  const { stdout } = await execFileAsync("node", [cliPath, "--help"]);
  assert.match(stdout, /BatchIn Developer CLI/);
  assert.match(stdout, /models/);
  assert.match(stdout, /chat/);
  assert.match(stdout, /verify/);
});

test("CLI verify command supports flags before positionals and clean JSON output", async () => {
  const server = createServer((req, res) => {
    assert.equal(req.url, "/v1/audit/rec_test_123/verify");
    assert.equal(req.headers.authorization, "Bearer test-key");
    res.setHeader("content-type", "application/json");
    res.end(
      JSON.stringify({
        record_id: "rec_test_123",
        valid: true,
        checks: [
          { name: "signature", valid: true },
          { name: "chain", valid: true },
        ],
      })
    );
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const { stdout } = await execFileAsync("node", [cliPath, "verify", "--json", "rec_test_123"], {
      env: {
        ...process.env,
        BATCHIN_API_KEY: "test-key",
        BATCHIN_API_BASE_URL: `http://127.0.0.1:${port}/v1`,
      },
    });
    const json = JSON.parse(stdout);
    assert.equal(json.record_id, "rec_test_123");
    assert.equal(json.valid, true);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});

test("CLI chat --model ... --json omits option values from prompt and emits pure JSON without ANSI", async () => {
  let seenBody = null;
  const server = createServer(async (req, res) => {
    let body = "";
    for await (const chunk of req) body += chunk;
    seenBody = JSON.parse(body);
    res.setHeader("content-type", "application/json");
    res.end(
      JSON.stringify({
        id: "chatcmpl-cli",
        choices: [{ message: { role: "assistant", content: "OK" } }],
        usage: { total_tokens: 5 },
      })
    );
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const { stdout } = await execFileAsync("node", [
      cliPath,
      "chat",
      "--model",
      "deepseek-v4.1-flash",
      "--endpoint",
      `http://127.0.0.1:${port}/v1`,
      "--json",
      "Hello",
      "world",
    ]);
    assert.equal(seenBody.model, "deepseek-v4.1-flash");
    assert.equal(seenBody.messages[0].content, "Hello world");
    assert.ok(!stdout.includes("\x1b["), "stdout must not contain ANSI codes under --json");
    const out = JSON.parse(stdout);
    assert.equal(out.id, "chatcmpl-cli");
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});

test("CLI verify supports offline --receipt and --evidence Ed25519 verification", async () => {
  const { privateKeyHex, publicKey } = generateEd25519KeyPair();
  const { receipt, evidence } = signBundle({
    recordId: "vaas_cli_bundle_01",
    receiptPayload: { model: "kimi-k3.1-pro", tokens: 90 },
    evidencePayload: { input_hash: "sha256:aaa", output_hash: "sha256:bbb" },
    privateKeyHex,
  });

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "batchin-cli-offline-"));
  const rPath = path.join(tmpDir, "receipt.json");
  const ePath = path.join(tmpDir, "evidence.json");
  fs.writeFileSync(rPath, JSON.stringify(receipt), "utf8");
  fs.writeFileSync(ePath, JSON.stringify(evidence), "utf8");

  try {
    const { stdout } = await execFileAsync("node", [
      cliPath,
      "verify",
      "--receipt",
      rPath,
      "--evidence",
      ePath,
      "--public-key",
      publicKey,
      "--json",
    ]);
    const parsed = JSON.parse(stdout);
    assert.equal(parsed.valid, true);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("CLI quote uses the documented endpoint override and quote payload", async () => {
  const server = createServer(async (req, res) => {
    assert.equal(req.url, "/v1/quote");
    assert.equal(req.headers.authorization, "Bearer test-key");
    let body = "";
    for await (const chunk of req) body += chunk;
    assert.deepEqual(JSON.parse(body), {
      model: "model-a",
      estimated_input_tokens: 100,
      estimated_output_tokens: 25,
    });
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify({ total: 0.01 }));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const { stdout } = await execFileAsync(
      "node",
      [cliPath, "quote", "model-a", "--input-tokens", "100", "--output-tokens", "25", "--endpoint", `http://127.0.0.1:${port}/v1`, "--json"],
      {
        env: { ...process.env, BATCHIN_API_KEY: "test-key", BATCHIN_API_BASE_URL: "https://invalid.example/v1" },
      }
    );
    assert.equal(JSON.parse(stdout).total, 0.01);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});

test("CLI trace queries the documented usage log route", async () => {
  const server = createServer((req, res) => {
    assert.equal(req.url, "/v1/usage/logs?run_id=run_test");
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify({ run_id: "run_test", steps: [] }));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const { stdout } = await execFileAsync("node", [
      cliPath,
      "trace",
      "run_test",
      "--endpoint",
      `http://127.0.0.1:${port}/v1`,
      "--json",
    ]);
    assert.equal(JSON.parse(stdout).run_id, "run_test");
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});

test("CLI doctor reports endpoint connectivity without emitting API key metadata", async () => {
  const server = createServer((req, res) => {
    assert.equal(req.url, "/v1/models");
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify({ object: "list", data: [{ id: "kimi-k3.1-pro" }, { id: "glm-5.4" }] }));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const { stdout } = await execFileAsync(
      "node",
      [cliPath, "doctor", "--endpoint", `http://127.0.0.1:${port}/v1`, "--json"],
      {
        env: { ...process.env, BATCHIN_API_KEY: "bi_live_do_not_log" },
      }
    );
    const parsed = JSON.parse(stdout);
    assert.equal(parsed.ok, true);
    assert.equal(parsed.modelCount, 2);
    assert.equal("apiKeySet" in parsed, false);
    assert.ok(!stdout.includes("bi_live_do_not_log"));
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});
