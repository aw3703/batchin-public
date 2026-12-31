import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { fileURLToPath } from "node:url";

import {
  VaasApiError,
  VaasClient,
  generateEd25519KeyPair,
  queryBaseL2Attestation,
  signBundle,
  signDetachedPayload,
  verifyBundle,
  verifyMerkleProof,
  verifyReceipt,
} from "../dist/client.js";

const execFileAsync = promisify(execFile);
const cliPath = fileURLToPath(new URL("../bin/vaas-verify.mjs", import.meta.url));

function sha256(str) {
  return createHash("sha256").update(str).digest("hex");
}

test("verifyMerkleProof should return true for empty proof when leaf matches root", () => {
  const leaf = "0x" + sha256("leaf_content");
  const result = verifyMerkleProof(leaf, [], leaf);
  assert.equal(result, true);
});

test("verifyMerkleProof should return false when leaf does not match root with empty proof", () => {
  const leaf = "0x" + sha256("leaf_content");
  const root = "0x" + sha256("other_content");
  const result = verifyMerkleProof(leaf, [], root);
  assert.equal(result, false);
});

test("verifyMerkleProof with explicit position object", () => {
  const leaf = "0x" + sha256("item_a");
  const sibling = "0x" + sha256("item_b");
  const expectedCombined = leaf.slice(2) + sibling.slice(2);
  const expectedRoot = "0x" + sha256(expectedCombined);

  const result = verifyMerkleProof(
    leaf,
    [{ position: "right", hash: sibling }],
    expectedRoot,
    (combined) => sha256(combined)
  );
  assert.equal(result, true);
});

test("verifyMerkleProof with string sibling (lexicographical ordering)", () => {
  const leaf = "0x" + sha256("leaf");
  const sibling = "0x" + sha256("sibling");
  const a = leaf.slice(2);
  const b = sibling.slice(2);
  const expectedCombined = a < b ? a + b : b + a;
  const expectedRoot = "0x" + sha256(expectedCombined);

  const result = verifyMerkleProof(leaf, [sibling], expectedRoot, (combined) => sha256(combined));
  assert.equal(result, true);
});

test("queryBaseL2Attestation does not call contract presence receipt verification", async () => {
  const result = await queryBaseL2Attestation("rec_test", {
    contractAddress: "0x0000000000000000000000000000000000000001",
    rpcUrl: "http://rpc.test",
    fetchImpl: async () => new Response(JSON.stringify({ result: "0x6000" }), { status: 200 }),
  });

  assert.equal(result.verified, false);
  assert.equal(result.verification, "receipt_not_checked");
});

test("queryBaseL2Attestation returns contract_not_configured when no address is supplied", async () => {
  const result = await queryBaseL2Attestation("rec_test");
  assert.equal(result.verified, false);
  assert.equal(result.contract, "");
  assert.equal(result.verification, "contract_not_configured");
});

test("VaasClient throws VaasApiError on non-ok HTTP responses and encodes recordId", async () => {
  let seenUrl = "";
  const client = new VaasClient({
    baseUrl: "https://api.batchin.tech",
    apiKey: "test-key",
    fetchImpl: async (url) => {
      seenUrl = String(url);
      return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
    },
  });

  await assert.rejects(
    async () => {
      await client.getReceipt("rec/with space?x=1");
    },
    (err) => {
      assert.ok(err instanceof VaasApiError);
      assert.equal(err.status, 404);
      return true;
    }
  );
  assert.equal(seenUrl, "https://api.batchin.tech/v1/audit/rec%2Fwith%20space%3Fx%3D1/receipt");
});

test("offline Ed25519 signBundle and verifyBundle roundtrip with tamper and production schema checks", () => {
  const { privateKeyHex, publicKey } = generateEd25519KeyPair();
  const { receipt, evidence } = signBundle({
    recordId: "vaas_ts_01",
    receiptPayload: { model: "deepseek-v4.1-flash", total_tokens: 120 },
    evidencePayload: { input_hash: "sha256:in1", output_hash: "sha256:out1", record_id: "vaas_ts_01" },
    privateKeyHex,
  });

  assert.equal(receipt.public_key, publicKey);
  assert.equal(verifyBundle({ receipt, evidence }).valid, true);

  // Separate record_signature on evidence (production schema) must verify cleanly
  const recSig = signDetachedPayload({ record_id: "vaas_ts_01", other: 1 }, privateKeyHex).signature;
  const prodReceipt = { ...receipt, schema_version: "https://batchin.tech/specs/vaas/receipt/v1", record_signature: recSig };
  const prodEvidence = { ...evidence, schema_version: "https://batchin.tech/specs/vaas/evidence/v1", record_signature: recSig };
  assert.notEqual(prodEvidence.record_signature, prodEvidence.signature);
  assert.equal(verifyBundle({ receipt: prodReceipt, evidence: prodEvidence }).valid, true);

  // Tampered payload fails
  const tampered = structuredClone(receipt);
  tampered.receipt_payload.total_tokens = 9999;
  assert.equal(verifyReceipt(tampered).valid, false);
  assert.equal(verifyBundle({ receipt: tampered, evidence }).valid, false);

  // Stripped hashes on BatchIn schema fails closed
  const missingHashReceipt = structuredClone(prodReceipt);
  delete missingHashReceipt.request_hash;
  assert.equal(verifyBundle({ receipt: missingHashReceipt, evidence: prodEvidence }).valid, false);
});

test("cross-language interoperability: verify Python batchin-vaas signed bundle in TypeScript and match bytes", () => {
  const pythonVector = {
    receipt: {
      receipt_payload: { model: "deepseek-v4.1-flash", total_tokens: 256, nested: { z: 1, a: "café" } },
      receipt_hash: "sha256:8255934fc048eec427650b9552df47e4a99246b7048d2d55c00b1f98303d8450",
      receipt_signature:
        "ed25519:cad467180509c8432787894769e05d2381ecab8377a9e3f34dc8161d91c15e975c82f529a93295d9c9f30771d8f010bfd78648dd5ea0e6b95e622035991d910d",
      public_key: "ed25519:pk_8a88e3dd7409f195fd52db2d3cba5d72ca6709bf1d94121bf3748801b40f6f5c",
      record_id: "vaas_xlang_001",
      record_signature:
        "ed25519:f80d2515ea207762a0a65cce3d24b45b363510c6afc22ec3dc433a4adb67e7dd8968a03551262e057797e01a01e38d96f92c25a43e4a57c1476be3aa7933f90c",
      request_hash: "sha256:aaa",
      response_hash: "sha256:bbb",
    },
    evidence: {
      record_id: "vaas_xlang_001",
      payload: { input_hash: "sha256:aaa", output_hash: "sha256:bbb", record_id: "vaas_xlang_001" },
      payload_hash: "sha256:76dd76dcf3cb5465ce161fc1fe57db23e1a3428ba267247f4709658f77442176",
      signature:
        "ed25519:f80d2515ea207762a0a65cce3d24b45b363510c6afc22ec3dc433a4adb67e7dd8968a03551262e057797e01a01e38d96f92c25a43e4a57c1476be3aa7933f90c",
      public_key: "ed25519:pk_8a88e3dd7409f195fd52db2d3cba5d72ca6709bf1d94121bf3748801b40f6f5c",
    },
  };

  const verified = verifyBundle(pythonVector);
  assert.equal(verified.valid, true);

  // Also confirm TS generates identical deterministic signatures from seed "01"*32
  const tsSigned = signBundle({
    recordId: "vaas_xlang_001",
    receiptPayload: { model: "deepseek-v4.1-flash", total_tokens: 256, nested: { z: 1, a: "café" } },
    evidencePayload: { input_hash: "sha256:aaa", output_hash: "sha256:bbb", record_id: "vaas_xlang_001" },
    privateKeyHex: "01".repeat(32),
  });
  assert.equal(tsSigned.receipt.receipt_signature, pythonVector.receipt.receipt_signature);
  assert.equal(tsSigned.evidence.signature, pythonVector.evidence.signature);
});

test("vaas-verify CLI offline mode verifies bundle and rejects mismatched public key", async () => {
  const { privateKeyHex, publicKey } = generateEd25519KeyPair();
  const { receipt, evidence } = signBundle({
    recordId: "vaas_cli_01",
    receiptPayload: { model: "glm-5.4", tokens: 42 },
    evidencePayload: { input_hash: "sha256:111", output_hash: "sha256:222" },
    privateKeyHex,
  });

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "vaas-cli-test-"));
  const receiptPath = path.join(tmpDir, "receipt.json");
  const evidencePath = path.join(tmpDir, "evidence.json");
  fs.writeFileSync(receiptPath, JSON.stringify(receipt), "utf8");
  fs.writeFileSync(evidencePath, JSON.stringify(evidence), "utf8");

  try {
    const { stdout } = await execFileAsync("node", [
      cliPath,
      "verify",
      "--receipt",
      receiptPath,
      "--evidence",
      evidencePath,
      "--public-key",
      publicKey,
      "--json",
    ]);
    const out = JSON.parse(stdout);
    assert.equal(out.valid, true);

    await assert.rejects(
      () =>
        execFileAsync("node", [
          cliPath,
          "verify",
          "--receipt",
          receiptPath,
          "--evidence",
          evidencePath,
          "--public-key",
          "ed25519:pk_0000000000000000000000000000000000000000000000000000000000000000",
          "--json",
        ]),
      (err) => err.code === 1
    );
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
