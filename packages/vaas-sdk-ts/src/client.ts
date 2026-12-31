import crypto from "node:crypto";

const PKCS8_ED25519_PREFIX = Buffer.from("302e020100300506032b657004220420", "hex");
const SPKI_ED25519_PREFIX = Buffer.from("302a300506032b6570032100", "hex");

export class VaasApiError extends Error {
  readonly status: number;
  readonly body: unknown;

  constructor(message: string, status: number, body: unknown = null) {
    super(message);
    this.name = "VaasApiError";
    this.status = status;
    this.body = body;
  }
}

export interface VaasClientOptions {
  baseUrl?: string;
  apiKey?: string;
  fetchImpl?: typeof fetch;
}

export interface VerificationCheck {
  name: string;
  valid: boolean;
}

export interface VerificationResult {
  valid: boolean;
  checks: VerificationCheck[];
  record_id?: string | null;
}

export interface Ed25519KeyPair {
  privateKeyHex: string;
  publicKey: string;
}

function normalizeJsonValue(value: unknown): unknown {
  if (value instanceof Date) {
    return value.toISOString();
  }
  if (Array.isArray(value)) {
    return value.map((item) => normalizeJsonValue(item));
  }
  if (value !== null && typeof value === "object") {
    const record = value as Record<string, unknown>;
    const sorted: Record<string, unknown> = {};
    for (const key of Object.keys(record).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))) {
      const prop = record[key];
      if (prop !== undefined) {
        sorted[key] = normalizeJsonValue(prop);
      }
    }
    return sorted;
  }
  return value;
}

/**
 * Deterministic canonical JSON matching Python's `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=False)`.
 */
export function canonicalJson(value: unknown): string {
  return JSON.stringify(normalizeJsonValue(value));
}

export function sha256Prefixed(data: string | Uint8Array): string {
  const hash = crypto.createHash("sha256").update(data).digest("hex");
  return `sha256:${hash}`;
}

function normalizePublicKeyHex(raw: string): string {
  return raw.replace(/^ed25519:/, "").replace(/^pk_/, "").trim();
}

function normalizePrivateKeyHex(raw: string): string {
  return raw.replace(/^ed25519:/, "").replace(/^sk_/, "").trim();
}

function normalizeSignatureHex(raw: string): string {
  return raw.replace(/^ed25519:/, "").trim();
}

export function generateEd25519KeyPair(): Ed25519KeyPair {
  const { publicKey, privateKey } = crypto.generateKeyPairSync("ed25519");
  const privDer = privateKey.export({ format: "der", type: "pkcs8" }) as Buffer;
  const pubDer = publicKey.export({ format: "der", type: "spki" }) as Buffer;
  const seedHex = privDer.subarray(privDer.length - 32).toString("hex");
  const pubHex = pubDer.subarray(pubDer.length - 32).toString("hex");
  return {
    privateKeyHex: seedHex,
    publicKey: `ed25519:pk_${pubHex}`,
  };
}

export function signDetachedPayload(
  payload: Record<string, unknown>,
  privateKeyHex: string
): { signature: string; publicKey: string } {
  const seedBytes = Buffer.from(normalizePrivateKeyHex(privateKeyHex), "hex");
  if (seedBytes.length !== 32) {
    throw new Error("Invalid Ed25519 private key seed: expected 32 bytes (64 hex chars).");
  }
  const privKey = crypto.createPrivateKey({
    key: Buffer.concat([PKCS8_ED25519_PREFIX, seedBytes]),
    format: "der",
    type: "pkcs8",
  });
  const pubDer = crypto.createPublicKey(privKey).export({ format: "der", type: "spki" }) as Buffer;
  const pubHex = pubDer.subarray(pubDer.length - 32).toString("hex");
  const message = Buffer.from(canonicalJson(payload), "utf8");
  const sigHex = crypto.sign(null, message, privKey).toString("hex");
  return {
    signature: `ed25519:${sigHex}`,
    publicKey: `ed25519:pk_${pubHex}`,
  };
}

export function verifyDetachedPayload(
  payload: Record<string, unknown>,
  signature: string,
  publicKey: string
): boolean {
  try {
    const pubBytes = Buffer.from(normalizePublicKeyHex(publicKey), "hex");
    const sigBytes = Buffer.from(normalizeSignatureHex(signature), "hex");
    if (pubBytes.length !== 32 || sigBytes.length !== 64) {
      return false;
    }
    const pubKeyObj = crypto.createPublicKey({
      key: Buffer.concat([SPKI_ED25519_PREFIX, pubBytes]),
      format: "der",
      type: "spki",
    });
    const message = Buffer.from(canonicalJson(payload), "utf8");
    return crypto.verify(null, message, pubKeyObj, sigBytes);
  } catch {
    return false;
  }
}

export function signReceipt(options: {
  receiptPayload: Record<string, unknown>;
  privateKeyHex: string;
  recordId?: string;
  recordSignature?: string;
  requestHash?: string;
  responseHash?: string;
}): Record<string, unknown> {
  const { signature, publicKey } = signDetachedPayload(options.receiptPayload, options.privateKeyHex);
  const receipt: Record<string, unknown> = {
    receipt_payload: options.receiptPayload,
    receipt_hash: sha256Prefixed(canonicalJson(options.receiptPayload)),
    receipt_signature: signature,
    public_key: publicKey,
  };
  if (options.recordId !== undefined) {
    receipt.record_id = options.recordId;
  }
  if (options.recordSignature !== undefined) {
    receipt.record_signature = options.recordSignature;
  }
  if (options.requestHash !== undefined) {
    receipt.request_hash = options.requestHash;
  }
  if (options.responseHash !== undefined) {
    receipt.response_hash = options.responseHash;
  }
  return receipt;
}

export function signEvidence(options: {
  payload: Record<string, unknown>;
  privateKeyHex: string;
  recordId: string;
  recordSignature?: string;
}): Record<string, unknown> {
  const { signature, publicKey } = signDetachedPayload(options.payload, options.privateKeyHex);
  const evidence: Record<string, unknown> = {
    record_id: options.recordId,
    payload: options.payload,
    payload_hash: sha256Prefixed(canonicalJson(options.payload)),
    signature,
    public_key: publicKey,
  };
  if (options.recordSignature !== undefined) {
    evidence.record_signature = options.recordSignature;
  }
  return evidence;
}

export function signBundle(options: {
  recordId: string;
  receiptPayload: Record<string, unknown>;
  evidencePayload: Record<string, unknown>;
  privateKeyHex: string;
}): { receipt: Record<string, unknown>; evidence: Record<string, unknown> } {
  const evidence = signEvidence({
    payload: options.evidencePayload,
    privateKeyHex: options.privateKeyHex,
    recordId: options.recordId,
  });
  const inputHash =
    typeof options.evidencePayload.input_hash === "string" && options.evidencePayload.input_hash.trim()
      ? options.evidencePayload.input_hash
      : undefined;
  const outputHash =
    typeof options.evidencePayload.output_hash === "string" && options.evidencePayload.output_hash.trim()
      ? options.evidencePayload.output_hash
      : undefined;
  const receipt = signReceipt({
    receiptPayload: options.receiptPayload,
    privateKeyHex: options.privateKeyHex,
    recordId: options.recordId,
    recordSignature: evidence.signature as string,
    requestHash: inputHash,
    responseHash: outputHash,
  });
  return { receipt, evidence };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function verifyReceipt(receipt: Record<string, unknown>): VerificationResult {
  const checks: VerificationCheck[] = [];
  const payload = receipt.receipt_payload;
  if (isPlainObject(payload)) {
    const hashOk = receipt.receipt_hash === sha256Prefixed(canonicalJson(payload));
    checks.push({ name: "receipt_hash", valid: hashOk });
    const sigOk = verifyDetachedPayload(
      payload,
      String(receipt.receipt_signature ?? ""),
      String(receipt.public_key ?? "")
    );
    checks.push({ name: "receipt_signature", valid: sigOk });
  } else {
    checks.push({ name: "receipt_hash", valid: false });
    checks.push({ name: "receipt_signature", valid: false });
  }
  return {
    valid: checks.every((c) => c.valid),
    checks,
    record_id: typeof receipt.record_id === "string" ? receipt.record_id : null,
  };
}

export function verifyEvidence(evidence: Record<string, unknown>): VerificationResult {
  const checks: VerificationCheck[] = [];
  const payload = evidence.payload;
  if (isPlainObject(payload)) {
    const hashOk = evidence.payload_hash === sha256Prefixed(canonicalJson(payload));
    checks.push({ name: "evidence_hash", valid: hashOk });
    const sigOk = verifyDetachedPayload(
      payload,
      String(evidence.signature ?? ""),
      String(evidence.public_key ?? evidence.key_id ?? "")
    );
    checks.push({ name: "evidence_signature", valid: sigOk });
  } else {
    checks.push({ name: "evidence_hash", valid: false });
    checks.push({ name: "evidence_signature", valid: false });
  }
  return {
    valid: checks.every((c) => c.valid),
    checks,
    record_id: typeof evidence.record_id === "string" ? evidence.record_id : null,
  };
}

export function verifyBundle(bundle: {
  receipt: Record<string, unknown>;
  evidence: Record<string, unknown>;
}): VerificationResult {
  const { receipt, evidence } = bundle;
  const receiptResult = verifyReceipt(receipt);
  const evidenceResult = verifyEvidence(evidence);
  const evidencePayload = isPlainObject(evidence.payload) ? evidence.payload : {};

  const reqHash = receipt.request_hash;
  const respHash = receipt.response_hash;
  const evInHash = evidencePayload.input_hash;
  const evOutHash = evidencePayload.output_hash;

  const hasPayloadHashes = [reqHash, respHash, evInHash, evOutHash].some((v) => v !== undefined && v !== null);
  const isBatchInSchema =
    String(receipt.schema_version ?? "").startsWith("https://batchin.tech/") ||
    String(evidence.schema_version ?? "").startsWith("https://batchin.tech/");

  const hashesOk =
    hasPayloadHashes || isBatchInSchema
      ? typeof reqHash === "string" &&
        reqHash.trim().length > 0 &&
        reqHash === evInHash &&
        typeof respHash === "string" &&
        respHash.trim().length > 0 &&
        respHash === evOutHash
      : true;

  const evidenceRecordSig = evidence.record_signature ?? evidence.signature;
  const evidencePubKey = evidence.public_key ?? evidence.key_id;

  const linkageOk =
    typeof receipt.record_id === "string" &&
    receipt.record_id.length > 0 &&
    receipt.record_id === evidence.record_id &&
    typeof receipt.record_signature === "string" &&
    receipt.record_signature.length > 0 &&
    receipt.record_signature === evidenceRecordSig &&
    typeof receipt.public_key === "string" &&
    receipt.public_key.length > 0 &&
    receipt.public_key === evidencePubKey &&
    hashesOk;

  const checks: VerificationCheck[] = [
    ...receiptResult.checks,
    ...evidenceResult.checks,
    { name: "bundle_linkage", valid: linkageOk },
  ];

  return {
    valid: checks.every((c) => c.valid),
    checks,
    record_id:
      typeof receipt.record_id === "string"
        ? receipt.record_id
        : typeof evidence.record_id === "string"
          ? evidence.record_id
          : null,
  };
}

export class VaasClient {
  private readonly baseUrl: string;
  private readonly apiKey?: string;
  private readonly fetchImpl: typeof fetch;

  constructor(options: VaasClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? "https://api.batchin.tech").replace(/\/$/, "").replace(/\/v1$/, "");
    this.apiKey = options.apiKey;
    this.fetchImpl = options.fetchImpl ?? fetch;
  }

  private async parseResponse(response: Response): Promise<unknown> {
    const rawText = await response.text();
    let parsed: unknown = null;
    if (rawText) {
      try {
        parsed = JSON.parse(rawText);
      } catch {
        parsed = rawText;
      }
    }
    if (!response.ok) {
      throw new VaasApiError(
        `BatchIn VaaS API error (${response.status}): ${typeof parsed === "string" ? parsed : JSON.stringify(parsed)}`,
        response.status,
        parsed
      );
    }
    return parsed;
  }

  private async get(path: string): Promise<unknown> {
    const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
      headers: {
        Accept: "application/json",
        ...(this.apiKey ? { Authorization: `Bearer ${this.apiKey}` } : {}),
      },
    });
    return this.parseResponse(response);
  }

  private async post(path: string, body: unknown): Promise<unknown> {
    const headers: Record<string, string> = {
      Accept: "application/json",
      "Content-Type": "application/json",
    };
    if (this.apiKey) {
      headers.Authorization = `Bearer ${this.apiKey}`;
    }
    const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });
    return this.parseResponse(response);
  }

  verifySignature(recordId: string): Promise<unknown> {
    return this.get(`/v1/audit/${encodeURIComponent(recordId)}/verify`);
  }

  getAudit(recordId: string): Promise<unknown> {
    return this.get(`/v1/audit/${encodeURIComponent(recordId)}`);
  }

  getEvidence(recordId: string): Promise<unknown> {
    return this.get(`/v1/audit/${encodeURIComponent(recordId)}/evidence`);
  }

  getReceipt(recordId: string): Promise<unknown> {
    return this.get(`/v1/audit/${encodeURIComponent(recordId)}/receipt`);
  }

  getBundle(recordId: string): Promise<unknown> {
    return this.get(`/v1/audit/${encodeURIComponent(recordId)}/bundle`);
  }

  verifyBundleRemote(bundle: { receipt: unknown; evidence: unknown }): Promise<unknown> {
    return this.post(`/v1/audit/verify-bundle`, bundle);
  }

  verifyBundle(bundle: { receipt: Record<string, unknown>; evidence: Record<string, unknown> }): Promise<VerificationResult> {
    return Promise.resolve(verifyBundle(bundle));
  }

  getChain(): Promise<unknown> {
    return this.get(`/v1/audit/chain/integrity`);
  }

  getPubkeyCurrent(): Promise<unknown> {
    return this.get(`/v1/audit/pubkey/current`);
  }

  getAnchorReadiness(): Promise<unknown> {
    return this.get(`/v1/vaas/anchors/readiness`);
  }

  anchorBase(recordId: string): Promise<unknown> {
    return this.post(`/v1/vaas/anchor/base`, { record_id: recordId });
  }

  anchorSolana(recordId: string): Promise<unknown> {
    return this.post(`/v1/vaas/anchor/solana`, { record_id: recordId });
  }

  requestTestnetAnchor(
    chain: "base" | "solana",
    network: "base-sepolia" | "solana-devnet",
    payload: { receipt_hash?: string; merkle_root?: string }
  ): Promise<unknown> {
    return this.post(`/v1/vaas/anchors/testnet`, { chain, network, ...payload });
  }
}

/**
 * Client-side Merkle inclusion proof verification helper.
 */
export function verifyMerkleProof(
  leafHash: string,
  proof: Array<{ position: "left" | "right"; hash: string } | string>,
  expectedRoot: string,
  hashFn?: (combined: string) => string
): boolean {
  let current = leafHash.toLowerCase().replace(/^0x/, "");
  const root = expectedRoot.toLowerCase().replace(/^0x/, "");

  if (proof.length === 0) {
    return current === root;
  }

  if (hashFn) {
    for (const item of proof) {
      if (typeof item === "string") {
        const sibling = item.toLowerCase().replace(/^0x/, "");
        current = current < sibling ? hashFn(current + sibling) : hashFn(sibling + current);
      } else {
        const sibling = item.hash.toLowerCase().replace(/^0x/, "");
        current = item.position === "left" ? hashFn(sibling + current) : hashFn(current + sibling);
      }
    }
    return current.toLowerCase().replace(/^0x/, "") === root;
  }

  return false;
}

export const BatchInVaaSClient = VaasClient;

/**
 * Lightweight Base L2 on-chain attestation reader (contract bytecode presence check only)
 */
export async function queryBaseL2Attestation(
  recordId: string,
  options: {
    contractAddress?: string;
    rpcUrl?: string;
    fetchImpl?: typeof fetch;
  } = {}
): Promise<{
  recordId: string;
  verified: boolean;
  contract: string;
  verification: "receipt_not_checked" | "rpc_unavailable" | "contract_not_configured";
}> {
  const contract = (options.contractAddress || "").trim();
  if (!contract) {
    return {
      recordId,
      verified: false,
      contract: "",
      verification: "contract_not_configured",
    };
  }
  const rpcUrl = options.rpcUrl || "https://sepolia.base.org";
  const fetcher = options.fetchImpl || fetch;

  try {
    const res = await fetcher(rpcUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "eth_getCode",
        params: [contract, "latest"],
      }),
    });
    const data = (await res.json()) as { result?: string };
    const hasCode = Boolean(data.result && data.result !== "0x");
    return {
      recordId,
      verified: false,
      contract,
      verification: hasCode ? "receipt_not_checked" : "rpc_unavailable",
    };
  } catch {
    return {
      recordId,
      verified: false,
      contract,
      verification: "rpc_unavailable",
    };
  }
}
