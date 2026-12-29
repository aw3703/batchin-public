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
