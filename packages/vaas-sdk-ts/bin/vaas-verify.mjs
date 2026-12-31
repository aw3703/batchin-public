#!/usr/bin/env node

/**
 * Verify a VaaS receipt bundle offline (Ed25519 + canonical SHA-256) or query
 * the authenticated BatchIn API (`--endpoint`) for a live hosted record.
 * Never fabricates receipts or anchors from a record ID alone.
 */
import fs from "node:fs";
import process from "node:process";
import { parseArgs } from "node:util";
import { verifyBundle } from "../dist/client.js";

function printHelp() {
  console.log(`
BatchIn VaaS verifier

Usage:
  npx @batchin/vaas verify <record_id> [options]
  npx @batchin/vaas verify --receipt <receipt.json> --evidence <evidence.json> [options]

Options:
  --receipt <path>     Local receipt JSON file (enables offline Ed25519 verification)
  --evidence <path>    Local evidence JSON file (enables offline Ed25519 verification)
  --public-key <key>   Expected Ed25519 public key tag (optional offline pin)
  --endpoint <url>     API endpoint for hosted lookup (default: https://api.batchin.tech)
  --json               Print verification result as JSON
  --help, -h           Show this help
`);
}

let parsed;
try {
  parsed = parseArgs({
    args: process.argv.slice(2),
    allowPositionals: true,
    options: {
      receipt: { type: "string" },
      evidence: { type: "string" },
      "public-key": { type: "string" },
      endpoint: { type: "string" },
      json: { type: "boolean", default: false },
      help: { type: "boolean", short: "h", default: false },
    },
  });
} catch (err) {
  console.error(err instanceof Error ? err.message : String(err));
  printHelp();
  process.exit(1);
}

const { values, positionals } = parsed;
if (values.help) {
  printHelp();
  process.exit(0);
}

const isJson = Boolean(values.json);
const command = positionals[0];
const recordId = command === "verify" ? positionals[1] : command;

if (command === "verify" || (!command && (values.receipt || values.evidence))) {
  // OK
} else if (!command) {
  printHelp();
  process.exit(1);
} else {
  console.error(`Unknown command: ${command}`);
  printHelp();
  process.exit(1);
}

async function runOffline() {
  if (!values.receipt || !values.evidence) {
    throw new Error("Both --receipt and --evidence are required for offline bundle verification.");
  }
  const receipt = JSON.parse(fs.readFileSync(values.receipt, "utf8"));
  const evidence = JSON.parse(fs.readFileSync(values.evidence, "utf8"));
  const result = verifyBundle({ receipt, evidence });

  if (values["public-key"]) {
    const pinned = values["public-key"].trim();
    const matches = receipt.public_key === pinned && (evidence.public_key ?? evidence.key_id) === pinned;
    result.checks.push({ name: "pinned_public_key", valid: matches });
    result.valid = result.checks.every((c) => c.valid);
  }

  if (isJson) {
    console.log(JSON.stringify(result, null, 2));
  } else {
    const checks = result.checks.map((item) => `${item.name}: ${item.valid ? "valid" : "invalid"}`).join(", ");
    console.log(result.valid ? "VaaS offline bundle verified" : "VaaS offline bundle verification failed");
    console.log(`Record ID: ${result.record_id ?? "unknown"}`);
    console.log(`Checks: ${checks}`);
  }
  if (!result.valid) process.exitCode = 1;
}

async function runRemote() {
  if (!recordId) {
    printHelp();
    process.exit(1);
  }
  const apiKey = process.env.BATCHIN_API_KEY;
  if (!apiKey) {
    console.error("BATCHIN_API_KEY is required to verify a hosted VaaS record.");
    process.exit(1);
  }
  const rawEndpoint = values.endpoint || process.env.BATCHIN_API_BASE_URL || "https://api.batchin.tech";
  const endpoint = rawEndpoint.replace(/\/$/, "").replace(/\/v1$/, "");
  const response = await fetch(`${endpoint}/v1/audit/${encodeURIComponent(recordId)}/verify`, {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${apiKey}`,
    },
  });
  const text = await response.text();
  let payload;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = text;
  }
  if (!response.ok) {
    throw new Error(`BatchIn API returned HTTP ${response.status}: ${JSON.stringify(payload)}`);
  }

  if (isJson) {
    console.log(JSON.stringify(payload, null, 2));
    if (payload?.valid !== true) process.exitCode = 1;
    return;
  }

  const valid = payload?.valid === true;
  const checks = Array.isArray(payload?.checks)
    ? payload.checks.map((item) => `${item.name ?? "check"}: ${item.valid ? "valid" : "invalid"}`).join(", ")
    : "none returned";
  console.log(valid ? "VaaS receipt verified" : "VaaS receipt verification failed");
  console.log(`Record ID: ${payload?.record_id ?? recordId}`);
  console.log(`Checks: ${checks}`);
  if (!valid) process.exitCode = 1;
}

const runner = values.receipt || values.evidence ? runOffline : runRemote;
runner().catch((error) => {
  console.error(`Verification failed: ${error instanceof Error ? error.message : String(error)}`);
  process.exitCode = 1;
});
