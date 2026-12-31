#!/usr/bin/env node

/**
 * BatchIn Developer CLI
 * Official command-line interface for BatchIn AI Inference Control Plane
 * and offline RFC 8032 Ed25519 VaaS receipt verification.
 */

import crypto from "node:crypto";
import fs from "node:fs";
import process from "node:process";
import { parseArgs } from "node:util";

type Json = Record<string, unknown> | unknown[] | string | number | boolean | null;

const bold = (s: string) => `\x1b[1m${s}\x1b[0m`;
const cyan = (s: string) => `\x1b[36m${s}\x1b[0m`;
const green = (s: string) => `\x1b[32m${s}\x1b[0m`;
const yellow = (s: string) => `\x1b[33m${s}\x1b[0m`;
const red = (s: string) => `\x1b[31m${s}\x1b[0m`;
const gray = (s: string) => `\x1b[90m${s}\x1b[0m`;

const SPKI_ED25519_PREFIX = Buffer.from("302a300506032b6570032100", "hex");

function normalizeJsonValue(value: unknown): unknown {
  if (value instanceof Date) return value.toISOString();
  if (Array.isArray(value)) return value.map((item) => normalizeJsonValue(item));
  if (value !== null && typeof value === "object") {
    const rec = value as Record<string, unknown>;
    const sorted: Record<string, unknown> = {};
    for (const key of Object.keys(rec).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))) {
      if (rec[key] !== undefined) sorted[key] = normalizeJsonValue(rec[key]);
    }
    return sorted;
  }
  return value;
}

function canonicalJson(value: unknown): string {
  return JSON.stringify(normalizeJsonValue(value));
}

function sha256Prefixed(data: string): string {
  return `sha256:${crypto.createHash("sha256").update(data).digest("hex")}`;
}

function verifyEd25519Payload(payload: Record<string, unknown>, signature: string, publicKey: string): boolean {
  try {
    const pubBytes = Buffer.from(publicKey.replace(/^ed25519:/, "").replace(/^pk_/, "").trim(), "hex");
    const sigBytes = Buffer.from(signature.replace(/^ed25519:/, "").trim(), "hex");
    if (pubBytes.length !== 32 || sigBytes.length !== 64) return false;
    const pubKey = crypto.createPublicKey({
      key: Buffer.concat([SPKI_ED25519_PREFIX, pubBytes]),
      format: "der",
      type: "spki",
    });
    return crypto.verify(null, Buffer.from(canonicalJson(payload), "utf8"), pubKey, sigBytes);
  } catch {
    return false;
  }
}

function verifyOfflineBundle(
  receipt: Record<string, unknown>,
  evidence: Record<string, unknown>,
  pinnedPublicKey?: string
): { valid: boolean; record_id: string | null; checks: Array<{ name: string; valid: boolean }> } {
  const checks: Array<{ name: string; valid: boolean }> = [];
  const rPayload = receipt.receipt_payload as Record<string, unknown> | undefined;
  if (rPayload && typeof rPayload === "object" && !Array.isArray(rPayload)) {
    checks.push({ name: "receipt_hash", valid: receipt.receipt_hash === sha256Prefixed(canonicalJson(rPayload)) });
    checks.push({
      name: "receipt_signature",
      valid: verifyEd25519Payload(rPayload, String(receipt.receipt_signature ?? ""), String(receipt.public_key ?? "")),
    });
  } else {
    checks.push({ name: "receipt_hash", valid: false }, { name: "receipt_signature", valid: false });
  }

  const ePayload = evidence.payload as Record<string, unknown> | undefined;
  if (ePayload && typeof ePayload === "object" && !Array.isArray(ePayload)) {
    checks.push({ name: "evidence_hash", valid: evidence.payload_hash === sha256Prefixed(canonicalJson(ePayload)) });
    checks.push({
      name: "evidence_signature",
      valid: verifyEd25519Payload(
        ePayload,
        String(evidence.signature ?? ""),
        String(evidence.public_key ?? evidence.key_id ?? "")
      ),
    });
  } else {
    checks.push({ name: "evidence_hash", valid: false }, { name: "evidence_signature", valid: false });
  }

  const evIn = ePayload && typeof ePayload === "object" ? ePayload.input_hash : undefined;
  const evOut = ePayload && typeof ePayload === "object" ? ePayload.output_hash : undefined;
  const hasPayloadHashes = [receipt.request_hash, receipt.response_hash, evIn, evOut].some(
    (v) => v !== undefined && v !== null
  );
  const isBatchInSchema =
    String(receipt.schema_version ?? "").startsWith("https://batchin.tech/") ||
    String(evidence.schema_version ?? "").startsWith("https://batchin.tech/");
  const hashesOk =
    hasPayloadHashes || isBatchInSchema
      ? typeof receipt.request_hash === "string" &&
        receipt.request_hash.trim().length > 0 &&
        receipt.request_hash === evIn &&
        typeof receipt.response_hash === "string" &&
        receipt.response_hash.trim().length > 0 &&
        receipt.response_hash === evOut
      : true;

  const linkageOk =
    typeof receipt.record_id === "string" &&
    receipt.record_id.length > 0 &&
    receipt.record_id === evidence.record_id &&
    typeof receipt.record_signature === "string" &&
    receipt.record_signature.length > 0 &&
    receipt.record_signature === (evidence.record_signature ?? evidence.signature) &&
    typeof receipt.public_key === "string" &&
    receipt.public_key.length > 0 &&
    receipt.public_key === (evidence.public_key ?? evidence.key_id) &&
    hashesOk;
  checks.push({ name: "bundle_linkage", valid: linkageOk });

  if (pinnedPublicKey) {
    const pinned = pinnedPublicKey.trim();
    checks.push({
      name: "pinned_public_key",
      valid: receipt.public_key === pinned && (evidence.public_key ?? evidence.key_id) === pinned,
    });
  }

  return {
    valid: checks.every((c) => c.valid),
    record_id: typeof receipt.record_id === "string" ? receipt.record_id : null,
    checks,
  };
}

function printBanner(): void {
  console.log(`
${bold(cyan("BatchIn Developer CLI"))} ${gray("v0.2.0")}
The Verification-First AI Inference & Agent Control Plane
`);
}

function printHelp(): void {
  printBanner();
  console.log(`${bold("USAGE:")}
  batchin <command> [arguments] [options]

${bold("COMMANDS:")}
  ${cyan("models")}                                   List models returned for the current API key
  ${cyan("chat")} <prompt>                            Run an interactive chat completion test
  ${cyan("bench")} [model]                            Measure one live request (not an SLA)
  ${cyan("verify")} <record-id>                       Verify cryptographic VaaS receipt via API
  ${cyan("verify")} --receipt <f> --evidence <f>      Verify a VaaS receipt bundle completely offline
  ${cyan("trace")} <run-id>                           Inspect multi-step autonomous agent trace and spend
  ${cyan("quote")} <model>                            Estimate token pricing for a given model
  ${cyan("doctor")}                                   Test network latency, API connectivity & credentials
  ${cyan("help")}                                     Show this help manual

${bold("OPTIONS:")}
  --model <name>          Specify a model returned by the catalog
  --endpoint <url>        Override default API base URL
  --input-tokens <n>      Estimated prompt tokens (for quote)
  --output-tokens <n>     Estimated completion tokens (for quote)
  --receipt <path>        Local receipt JSON file (offline verify)
  --evidence <path>       Local evidence JSON file (offline verify)
  --public-key <key>      Expected Ed25519 public key tag (optional pin)
  --json                  Output raw JSON without ANSI formatting
`);
}

async function request(baseUrl: string, apiKey: string | undefined, path: string, init: RequestInit = {}): Promise<Json> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (apiKey) {
    headers.set("Authorization", `Bearer ${apiKey}`);
  }
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${baseUrl}${path}`, { ...init, headers });
  const text = await response.text();
  let payload: unknown;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = text;
  }

  if (!response.ok) {
    throw new Error(`BatchIn API returned HTTP ${response.status}: ${JSON.stringify(payload)}`);
  }
  return payload as Json;
}

async function cmdModels(baseUrl: string, apiKey: string | undefined, isJson: boolean): Promise<void> {
  const res = (await request(baseUrl, apiKey, "/models")) as { data?: Array<{ id: string; object: string; owned_by?: string }> };
  if (isJson) {
    console.log(JSON.stringify(res, null, 2));
    return;
  }
  console.log(bold(green("Models returned for this API key:")));
  const models = res.data ?? [];
  for (const m of models) {
    console.log(`  • ${bold(cyan(m.id.padEnd(28)))} ${gray(m.owned_by ?? "batchin")}`);
  }
  console.log(gray(`\nTotal catalog rows: ${models.length}`));
}

async function cmdChat(
  baseUrl: string,
  apiKey: string | undefined,
  prompt: string,
  model: string,
  isJson: boolean
): Promise<void> {
  if (!prompt) {
    throw new Error("usage: batchin chat \"Your prompt here\" --model <model>");
  }
  if (!model) {
    throw new Error("Choose --model from the authenticated `batchin models` catalog.");
  }
  if (!isJson) {
    console.log(gray(`Querying ${model}...`));
  }
  const startTime = Date.now();
  const payload = {
    model,
    messages: [{ role: "user", content: prompt }],
  };
  const res = (await request(baseUrl, apiKey, "/chat/completions", {
    method: "POST",
    body: JSON.stringify(payload),
  })) as { choices?: Array<{ message?: { content?: string } }>; usage?: { total_tokens?: number } };

  const elapsedMs = Date.now() - startTime;
  if (isJson) {
    console.log(JSON.stringify(res, null, 2));
    return;
  }

  const content = res.choices?.[0]?.message?.content ?? "";
  console.log(`\n${bold("Response:")}\n${content}\n`);
  console.log(gray(`Latency: ${elapsedMs}ms | Tokens: ${res.usage?.total_tokens ?? "N/A"}`));
}

async function cmdVerify(
  baseUrl: string,
  apiKey: string | undefined,
  recordId: string | undefined,
  receiptFile: string | undefined,
  evidenceFile: string | undefined,
  pinnedPublicKey: string | undefined,
  isJson: boolean
): Promise<void> {
  if (receiptFile || evidenceFile) {
    if (!receiptFile || !evidenceFile) {
      throw new Error("Both --receipt and --evidence files are required for offline bundle verification.");
    }
    const receipt = JSON.parse(fs.readFileSync(receiptFile, "utf8")) as Record<string, unknown>;
    const evidence = JSON.parse(fs.readFileSync(evidenceFile, "utf8")) as Record<string, unknown>;
    const result = verifyOfflineBundle(receipt, evidence, pinnedPublicKey);

    if (isJson) {
      console.log(JSON.stringify(result, null, 2));
      if (!result.valid) process.exitCode = 1;
      return;
    }

    const checks = result.checks.map((c) => `${c.name}: ${c.valid ? "valid" : "invalid"}`).join(", ");
    console.log(`
${bold(result.valid ? green("VaaS Offline Bundle Verified") : red("VaaS Offline Bundle Verification Failed"))}
${gray("--------------------------------------------------------------------------------")}
  ${bold("Record ID:")}         ${result.record_id ?? "unknown"}
  ${bold("Status:")}            ${result.valid ? green("verified") : red("failed")}
  ${bold("Checks:")}            ${checks}
${gray("--------------------------------------------------------------------------------")}
`);
    if (!result.valid) process.exitCode = 1;
    return;
  }

  if (!recordId) {
    throw new Error("usage: batchin verify <record-id> | batchin verify --receipt <file> --evidence <file>");
  }

  const result = (await request(baseUrl, apiKey, `/audit/${encodeURIComponent(recordId)}/verify`)) as {
    valid?: boolean;
    checks?: Array<{ name?: string; valid?: boolean }>;
  };

  if (isJson) {
    console.log(JSON.stringify(result, null, 2));
    if (result.valid !== true) process.exitCode = 1;
    return;
  }

  const checks = (result.checks ?? [])
    .map((check) => `${check.name ?? "check"}: ${check.valid ? "valid" : "invalid"}`)
    .join(", ");
  const valid = result.valid === true;

  console.log(`
${bold(valid ? green("VaaS Cryptographic Receipt Verified") : red("VaaS Cryptographic Receipt Verification Failed"))}
${gray("--------------------------------------------------------------------------------")}
  ${bold("Record ID:")}         ${recordId}
  ${bold("Status:")}            ${valid ? green("verified") : red("failed")}
  ${bold("Checks:")}            ${checks || "none returned"}
${gray("--------------------------------------------------------------------------------")}
`);
  if (!valid) process.exitCode = 1;
}

async function cmdDoctor(baseUrl: string, apiKey: string | undefined, isJson: boolean): Promise<void> {
  const start = Date.now();
  try {
    await request(baseUrl, apiKey, "/models");
    const pingMs = Date.now() - start;
    if (isJson) {
      console.log(JSON.stringify({ ok: true, endpoint: baseUrl, apiKeySet: Boolean(apiKey), pingMs }, null, 2));
      return;
    }
    console.log(bold("Running BatchIn Doctor Diagnostics..."));
    console.log(`  • API Endpoint: ${cyan(baseUrl)}`);
    console.log(`  • API Key:      ${apiKey ? green("Configured (BATCHIN_API_KEY set)") : yellow("Missing (BATCHIN_API_KEY not set)")}`);
    console.log(`  • Network Ping: ${green(`${pingMs}ms (HTTP 200 OK)`)}`);
    console.log(bold(green("\nAPI connectivity check passed. Model and payment readiness were not tested.")));
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    if (isJson) {
      console.log(JSON.stringify({ ok: false, endpoint: baseUrl, apiKeySet: Boolean(apiKey), error: msg }, null, 2));
      process.exitCode = 1;
      return;
    }
    console.log(bold("Running BatchIn Doctor Diagnostics..."));
    console.log(`  • API Endpoint: ${cyan(baseUrl)}`);
    console.log(`  • API Key:      ${apiKey ? green("Configured (BATCHIN_API_KEY set)") : yellow("Missing (BATCHIN_API_KEY not set)")}`);
    console.log(`  • Network Ping: ${red("Failed: " + msg)}`);
    console.log(bold(red("\nDoctor found issues connecting to the API.")));
    process.exitCode = 1;
  }
}

async function cmdQuote(
  baseUrl: string,
  apiKey: string | undefined,
  targetModel: string,
  inputTokensRaw: string | undefined,
  outputTokensRaw: string | undefined,
  isJson: boolean
): Promise<void> {
  if (!targetModel) {
    throw new Error("usage: batchin quote <model> --input-tokens <n> --output-tokens <n>");
  }
  const estimatedInputTokens = Number(inputTokensRaw);
  const estimatedOutputTokens = Number(outputTokensRaw);
  if (
    inputTokensRaw === undefined ||
    outputTokensRaw === undefined ||
    !Number.isFinite(estimatedInputTokens) ||
    !Number.isFinite(estimatedOutputTokens) ||
    estimatedInputTokens < 0 ||
    estimatedOutputTokens < 0
  ) {
    throw new Error("quote requires non-negative --input-tokens and --output-tokens values");
  }
  const result = await request(baseUrl, apiKey, "/quote", {
    method: "POST",
    body: JSON.stringify({
      model: targetModel,
      estimated_input_tokens: estimatedInputTokens,
      estimated_output_tokens: estimatedOutputTokens,
    }),
  });
  console.log(JSON.stringify(result, null, 2));
  void isJson;
}

async function cmdTrace(baseUrl: string, apiKey: string | undefined, runId: string, isJson: boolean): Promise<void> {
  if (!runId) {
    throw new Error("usage: batchin trace <run-id>");
  }
  const result = await request(baseUrl, apiKey, `/usage/logs?run_id=${encodeURIComponent(runId)}`);
  console.log(JSON.stringify(result, null, 2));
  void isJson;
}

async function cmdBench(baseUrl: string, apiKey: string | undefined, targetModel: string, isJson: boolean): Promise<void> {
  if (!targetModel) {
    throw new Error("Choose a model from the authenticated `batchin models` catalog.");
  }
  if (!isJson) {
    console.log(bold(cyan(`\nBenchmarking latency & throughput for ${targetModel}...`)));
  }
  const t0 = performance.now();
  const res = (await request(baseUrl, apiKey, "/chat/completions", {
    method: "POST",
    body: JSON.stringify({
      model: targetModel,
      messages: [{ role: "user", content: "State 1 sentence." }],
      max_tokens: 32,
    }),
  })) as Record<string, any>;
  const durationMs = Math.round(performance.now() - t0);
  const completionTokens = res.usage?.completion_tokens || 1;
  const tps = Math.round((completionTokens / (durationMs / 1000)) * 10) / 10;

  if (isJson) {
    console.log(JSON.stringify({ model: targetModel, durationMs, completionTokens, tps }, null, 2));
    return;
  }

  console.log(`  • Model: ${bold(targetModel)}`);
  console.log(`  • Response Time: ${green(`${durationMs} ms`)}`);
  console.log(`  • Estimated Speed: ${green(`${tps} tokens/sec`)}`);
  console.log(`  • Sample Completion: ${gray(res.choices?.[0]?.message?.content?.trim() || "OK")}\n`);
}

let parsedIsJson = false;

async function main(): Promise<void> {
  const { values, positionals } = parseArgs({
    args: process.argv.slice(2),
    allowPositionals: true,
    options: {
      model: { type: "string" },
      endpoint: { type: "string" },
      "input-tokens": { type: "string" },
      "output-tokens": { type: "string" },
      receipt: { type: "string" },
      evidence: { type: "string" },
      "public-key": { type: "string" },
      json: { type: "boolean", default: false },
      help: { type: "boolean", short: "h", default: false },
    },
  });

  parsedIsJson = Boolean(values.json);
  const baseUrl = (values.endpoint ?? process.env.BATCHIN_API_BASE_URL ?? "https://api.batchin.tech/v1").replace(/\/$/, "");
  const apiKey = process.env.BATCHIN_API_KEY;
  const model = values.model ?? "";
  const command = positionals[0] ?? "help";

  if (values.help || command === "help") {
    printHelp();
    return;
  }

  if (command === "models") {
    await cmdModels(baseUrl, apiKey, parsedIsJson);
    return;
  }
  if (command === "chat") {
    const prompt = positionals.slice(1).join(" ");
    await cmdChat(baseUrl, apiKey, prompt, model, parsedIsJson);
    return;
  }
  if (command === "bench") {
    const targetModel = positionals[1] ?? model;
    await cmdBench(baseUrl, apiKey, targetModel, parsedIsJson);
    return;
  }
  if (command === "verify") {
    await cmdVerify(
      baseUrl,
      apiKey,
      positionals[1],
      values.receipt,
      values.evidence,
      values["public-key"],
      parsedIsJson
    );
    return;
  }
  if (command === "doctor") {
    await cmdDoctor(baseUrl, apiKey, parsedIsJson);
    return;
  }
  if (command === "quote") {
    const targetModel = positionals[1] ?? model;
    await cmdQuote(baseUrl, apiKey, targetModel, values["input-tokens"], values["output-tokens"], parsedIsJson);
    return;
  }
  if (command === "trace") {
    await cmdTrace(baseUrl, apiKey, positionals[1], parsedIsJson);
    return;
  }

  printHelp();
}

main().catch((error: unknown) => {
  const msg = error instanceof Error ? error.message : String(error);
  if (parsedIsJson) {
    console.error(JSON.stringify({ error: msg }));
  } else {
    console.error(red(msg));
  }
  process.exitCode = 1;
});
