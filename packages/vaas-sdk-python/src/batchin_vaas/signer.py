"""Offline RFC 8032 Ed25519 receipt and evidence bundle signer for BatchIn VaaS (RFC-0001).

Enables self-hosted vLLM, Ollama, or custom inference gateways to issue
verifiable cryptographic execution receipts compatible with `batchin_vaas.verifier`.
"""

from __future__ import annotations

import hashlib
from typing import Any

import nacl.encoding
import nacl.signing

from .verifier import canonicalize


def generate_keypair() -> tuple[str, str]:
    """Generate an Ed25519 keypair returning (private_key_hex, 'ed25519:pk_<pub_hex>')."""
    signing_key = nacl.signing.SigningKey.generate()
    priv_hex = signing_key.encode(encoder=nacl.encoding.HexEncoder).decode("ascii")
    pub_hex = signing_key.verify_key.encode(encoder=nacl.encoding.HexEncoder).decode("ascii")
    return priv_hex, f"ed25519:pk_{pub_hex}"


def _sha256_prefixed(payload: dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(canonicalize(payload).encode("utf-8")).hexdigest()


def sign_detached_payload(*, payload: dict[str, Any], private_key_hex: str) -> tuple[str, str]:
    """Sign canonicalized JSON payload, returning ('ed25519:<sig_hex>', 'ed25519:pk_<pub_hex>')."""
    clean_priv = private_key_hex.removeprefix("ed25519:sk_").removeprefix("ed25519:")
    signing_key = nacl.signing.SigningKey(clean_priv, encoder=nacl.encoding.HexEncoder)
    signed = signing_key.sign(canonicalize(payload).encode("utf-8"))
    sig_hex = signed.signature.hex()
    pub_hex = signing_key.verify_key.encode(encoder=nacl.encoding.HexEncoder).decode("ascii")
    return f"ed25519:{sig_hex}", f"ed25519:pk_{pub_hex}"


def sign_receipt(
    *,
    receipt_payload: dict[str, Any],
    private_key_hex: str,
    record_id: str | None = None,
    record_signature: str | None = None,
) -> dict[str, Any]:
    """Create a verifiable RFC-0001 VaaS receipt dictionary."""
    signature, public_key = sign_detached_payload(payload=receipt_payload, private_key_hex=private_key_hex)
    receipt: dict[str, Any] = {
        "receipt_payload": receipt_payload,
        "receipt_hash": _sha256_prefixed(receipt_payload),
        "receipt_signature": signature,
        "public_key": public_key,
    }
    if record_id is not None:
        receipt["record_id"] = record_id
    if record_signature is not None:
        receipt["record_signature"] = record_signature
    return receipt


def sign_evidence(
    *,
    payload: dict[str, Any],
    private_key_hex: str,
    record_id: str,
) -> dict[str, Any]:
    """Create a verifiable RFC-0001 evidence artifact dictionary."""
    signature, public_key = sign_detached_payload(payload=payload, private_key_hex=private_key_hex)
    return {
        "record_id": record_id,
        "payload": payload,
        "payload_hash": _sha256_prefixed(payload),
        "signature": signature,
        "public_key": public_key,
    }


def sign_bundle(
    *,
    record_id: str,
    receipt_payload: dict[str, Any],
    evidence_payload: dict[str, Any],
    private_key_hex: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Sign a cryptographically linked (receipt, evidence) RFC-0001 bundle."""
    evidence = sign_evidence(
        payload=evidence_payload,
        private_key_hex=private_key_hex,
        record_id=record_id,
    )
    receipt = sign_receipt(
        receipt_payload=receipt_payload,
        private_key_hex=private_key_hex,
        record_id=record_id,
        record_signature=evidence["signature"],
    )
    if isinstance(evidence_payload.get("input_hash"), str) and evidence_payload["input_hash"].strip():
        receipt["request_hash"] = evidence_payload["input_hash"]
    if isinstance(evidence_payload.get("output_hash"), str) and evidence_payload["output_hash"].strip():
        receipt["response_hash"] = evidence_payload["output_hash"]
    return receipt, evidence
