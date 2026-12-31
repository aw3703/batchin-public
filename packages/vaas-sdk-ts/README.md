# @batchin/vaas

Official TypeScript SDK and standalone CLI verifier for **BatchIn VaaS (Verifiable AI as a Service)**.

Provides zero-dependency client-side RFC 8032 Ed25519 signing and verification (`node:crypto`), canonical JSON SHA-256 verification (`batchin.canonical-json.v1`), and Merkle inclusion proof checks — completely interoperable with `batchin-vaas` (Python) and the hosted BatchIn VaaS endpoints.

---

## Installation

Build from this monorepo (packages are distributed from GitHub source):

```bash
git clone https://github.com/aw3703/batchin-public.git
cd batchin-public
npm ci && npm run build
```

Run the standalone CLI verifier from the built workspace:

```bash
# Offline Ed25519 bundle verification (no API key or network required)
node packages/vaas-sdk-ts/bin/vaas-verify.mjs verify --receipt receipt.json --evidence evidence.json

# Hosted API record verification
node packages/vaas-sdk-ts/bin/vaas-verify.mjs verify <record_id>
```

---

## Usage

### 1. Offline RFC 8032 Ed25519 Receipt & Bundle Signing / Verification

```typescript
import {
  generateEd25519KeyPair,
  signBundle,
  verifyBundle,
} from "@batchin/vaas";

const { privateKeyHex } = generateEd25519KeyPair();

const { receipt, evidence } = signBundle({
  recordId: "vaas_local_001",
  receiptPayload: { model: "deepseek-v4.1-flash", total_tokens: 180 },
  evidencePayload: {
    input_hash: "sha256:...",
    output_hash: "sha256:...",
  },
  privateKeyHex,
});

const result = verifyBundle({ receipt, evidence });
console.log("Valid:", result.valid, result.checks);
```

### 2. Hosted VaaS Client Verification

```typescript
import { VaasClient } from "@batchin/vaas";

const vaas = new VaasClient({
  baseUrl: "https://api.batchin.tech",
  apiKey: process.env.BATCHIN_API_KEY,
});

const recordId = "vaas_98bf12";
const receipt = (await vaas.getReceipt(recordId)) as Record<string, unknown>;
const evidence = (await vaas.getEvidence(recordId)) as Record<string, unknown>;

const result = await vaas.verifyBundle({ receipt, evidence });
console.log("Bundle verification status:", result);
```

### 3. Client-Side Merkle Inclusion Proof

```typescript
import { verifyMerkleProof } from "@batchin/vaas";

const isValid = verifyMerkleProof(
  "0xleaf_hash...",
  [{ position: "left", hash: "0xsibling_hash..." }],
  "0xexpected_root..."
);

console.log("Merkle proof valid:", isValid);
```
