# RFC-0001: Verifiable AI as a Service (VaaS) Protocol Specification v1.0

- **RFC Number**: 0001
- **Title**: Verifiable AI as a Service (VaaS) Protocol Specification
- **Authors**: BatchIn Architecture Working Group (`architect@batchin.tech`)
- **Status**: Implemented / Standard
- **Created**: 2026-03-15
- **Updated**: 2026-12-31
- **Public Verification Keys**: Published by the hosted API at `/v1/audit/pubkey/current` and `/v1/vaas/public-key`

---

## 1. Abstract

When autonomous agents execute auditable workflows, plain API response logs offer no cryptographic integrity or tamper detection.

**VaaS (Verifiable AI as a Service)** defines a canonical JSON serialization and **RFC 8032 Ed25519** detached signature format for **receipt** and **evidence** bundles. Any client or auditor can verify a VaaS bundle completely offline in Python (`batchin-vaas`) or TypeScript (`@batchin/vaas` / `@batchin/cli`) with zero network calls.

Optional chain anchoring endpoints (`/v1/vaas/anchors/readiness`) are readiness-gated by the hosted control plane; offline verification validates cryptographic hashes and Ed25519 signatures over `batchin.canonical-json.v1` payloads directly rather than assuming any on-chain settlement.

---

## 2. Canonicalization & Cryptography

- **Canonical Serialization (`batchin.canonical-json.v1`)**:
  Objects have keys sorted lexicographically by Unicode code point recursively, lists preserve element order, and JSON is serialized with no insignificant whitespace (`separators=(",", ":")` and UTF-8 unescaped characters `ensure_ascii=False` in Python; matching `normalizeJsonValue` + `JSON.stringify` in TypeScript).
- **Content Digests**:
  SHA-256 hex digests formatted with prefix `sha256:<64-lowercase-hex-chars>`.
- **Signature Encoding**:
  RFC 8032 Ed25519 signatures formatted as `ed25519:<128-lowercase-hex-chars>` and public keys formatted as `ed25519:pk_<64-lowercase-hex-chars>` (or `ed25519:<hex>`).

---

## 3. Receipt & Evidence Bundle Schema

A verifiable bundle consists of paired `receipt` and `evidence` JSON objects:

1. **Receipt Checks**:
   - `receipt.receipt_hash == "sha256:" + sha256(canonical(receipt.receipt_payload))`
   - `Ed25519Verify(receipt.public_key, canonical(receipt.receipt_payload), receipt.receipt_signature)`
2. **Evidence Checks**:
   - `evidence.payload_hash == "sha256:" + sha256(canonical(evidence.payload))`
   - `Ed25519Verify(evidence.public_key || evidence.key_id, canonical(evidence.payload), evidence.signature)`
3. **Bundle Linkage Checks**:
   - Non-empty matching `record_id` on both objects (`receipt.record_id == evidence.record_id`)
   - Matching audit record signature (`receipt.record_signature == (evidence.record_signature || evidence.signature)`)
   - Matching signer public key (`receipt.public_key == (evidence.public_key || evidence.key_id)`)
   - Non-empty matching `request_hash == evidence.payload.input_hash` and `response_hash == evidence.payload.output_hash` whenever payload hashes or BatchIn `schema_version` envelopes are present.

---

## 4. Offline Verification Workflow

1. Obtain the bundle via `/v1/audit/{record_id}/receipt` and `/v1/audit/{record_id}/evidence` (or generate one locally using `batchin_vaas.sign_bundle` / `signBundle` from `@batchin/vaas`).
2. Run offline verification with zero network calls:
   ```bash
   batchin-vaas-verify --receipt receipt.json --evidence evidence.json
   # or
   node packages/vaas-sdk-ts/bin/vaas-verify.mjs verify --receipt receipt.json --evidence evidence.json
   ```
3. Pin the expected issuer key via `--public-key <ed25519:pk_...>` when validating against a known deployment key.
