from __future__ import annotations

import copy
import sys
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from batchin_vaas import (  # noqa: E402
    generate_keypair,
    sign_bundle,
    sign_receipt,
    verify_bundle,
    verify_receipt,
)


def test_offline_sign_and_verify_receipt_roundtrip() -> None:
    priv_hex, pub_key = generate_keypair()
    payload = {
        "model": "deepseek-v4.1-flash",
        "prompt_tokens": 120,
        "completion_tokens": 45,
        "cost_usd": "0.0000189",
    }
    receipt = sign_receipt(receipt_payload=payload, private_key_hex=priv_hex)
    assert receipt["public_key"] == pub_key
    result = verify_receipt(receipt)
    assert result["valid"] is True

    # Tampering must fail verification
    tampered = copy.deepcopy(receipt)
    tampered["receipt_payload"]["completion_tokens"] = 999
    assert verify_receipt(tampered)["valid"] is False


def test_offline_sign_and_verify_bundle_roundtrip() -> None:
    priv_hex, _ = generate_keypair()
    receipt, evidence = sign_bundle(
        record_id="rec_local_001",
        receipt_payload={"model": "kimi-k3.1-pro", "total_tokens": 500},
        evidence_payload={"input_sha256": "abc123", "output_sha256": "def456"},
        private_key_hex=priv_hex,
    )
    res = verify_bundle(receipt=receipt, evidence=evidence)
    assert res["valid"] is True


def test_production_schema_bundle_separate_record_and_evidence_signatures() -> None:
    import hashlib
    from batchin_vaas.signer import sign_detached_payload, sign_evidence, sign_receipt
    from batchin_vaas.verifier import canonicalize

    priv_hex, pub_key = generate_keypair()
    in_hash = "sha256:" + hashlib.sha256(b"prompt").hexdigest()
    out_hash = "sha256:" + hashlib.sha256(b"answer").hexdigest()
    record_sig, _ = sign_detached_payload(
        payload={"record_id": "vaas_prod_01", "input_hash": in_hash, "output_hash": out_hash, "chain_prev": "genesis"},
        private_key_hex=priv_hex,
    )

    ev_payload = {"record_id": "vaas_prod_01", "input_hash": in_hash, "output_hash": out_hash}
    evidence = sign_evidence(payload=ev_payload, private_key_hex=priv_hex, record_id="vaas_prod_01")
    evidence["schema_version"] = "https://batchin.tech/specs/vaas/evidence/v1"
    evidence["record_signature"] = record_sig
    assert evidence["record_signature"] != evidence["signature"]

    receipt = sign_receipt(
        receipt_payload={"record_id": "vaas_prod_01", "model": "deepseek-v4-pro"},
        private_key_hex=priv_hex,
        record_id="vaas_prod_01",
        record_signature=record_sig,
    )
    receipt["schema_version"] = "https://batchin.tech/specs/vaas/receipt/v1"
    receipt["request_hash"] = in_hash
    receipt["response_hash"] = out_hash

    assert verify_bundle(receipt=receipt, evidence=evidence)["valid"] is True

    # Missing request_hash/response_hash linkage on BatchIn schema must fail closed
    stripped_receipt = copy.deepcopy(receipt)
    stripped_receipt.pop("request_hash")
    stripped_evidence = copy.deepcopy(evidence)
    stripped_evidence["payload"] = {"record_id": "vaas_prod_01"}
    stripped_evidence["payload_hash"] = "sha256:" + hashlib.sha256(
        canonicalize(stripped_evidence["payload"]).encode("utf-8")
    ).hexdigest()
    sig2, _ = sign_detached_payload(payload=stripped_evidence["payload"], private_key_hex=priv_hex)
    stripped_evidence["signature"] = sig2
    assert pub_key == receipt["public_key"]
    assert verify_bundle(receipt=stripped_receipt, evidence=stripped_evidence)["valid"] is False


def test_cross_language_node_ts_vector_verified_by_python() -> None:
    import json
    import shutil
    import subprocess

    dist_client = Path(__file__).resolve().parents[2] / "vaas-sdk-ts" / "dist" / "client.js"
    node_bin = shutil.which("node")
    if not dist_client.exists() or not node_bin:
        return

    script = (
        f"import {{ generateEd25519KeyPair, signBundle }} from {json.dumps(dist_client.as_uri())};"
        "const { privateKeyHex } = generateEd25519KeyPair();"
        "const bundle = signBundle({ recordId: 'vaas_node2py', receiptPayload: { model: 'qwen3.8-max', b: 2, a: 'hello-π' }, evidencePayload: { input_hash: 'sha256:in', output_hash: 'sha256:out' }, privateKeyHex });"
        "console.log(JSON.stringify(bundle));"
    )
    proc = subprocess.run([node_bin, "--input-type=module", "-e", script], check=True, capture_output=True, text=True)
    bundle = json.loads(proc.stdout)
    res = verify_bundle(receipt=bundle["receipt"], evidence=bundle["evidence"])
    assert res["valid"] is True
