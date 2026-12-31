from __future__ import annotations

import hashlib
import os
import sys

# Allow direct execution from a fresh checkout without editable install
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../packages/sdk-python/src")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../packages/vaas-sdk-python/src")))

from batchin import BatchIn  # noqa: E402
from batchin_vaas import generate_keypair, sign_bundle, verify_bundle  # noqa: E402


def main() -> int:
    # 1. Offline RFC-0001 VaaS receipt signing & verification (works without an API key)
    priv_hex, pub_key = generate_keypair()
    prompt_text = "Summarize RFC 8032 Ed25519 verification in one sentence."
    completion_text = "Ed25519 verifies canonical payload signatures offline using the signer public key."
    receipt, evidence = sign_bundle(
        record_id="vaas_quickstart_py",
        receipt_payload={"model": "deepseek-v4.1-flash", "prompt": prompt_text},
        evidence_payload={
            "record_id": "vaas_quickstart_py",
            "input_hash": "sha256:" + hashlib.sha256(prompt_text.encode("utf-8")).hexdigest(),
            "output_hash": "sha256:" + hashlib.sha256(completion_text.encode("utf-8")).hexdigest(),
        },
        private_key_hex=priv_hex,
    )
    verified = verify_bundle(receipt=receipt, evidence=evidence)
    assert verified["valid"] is True, verified
    print(f"Offline VaaS bundle verified with key {pub_key}: valid={verified['valid']}")

    # 2. Live API call when BATCHIN_API_KEY is configured
    api_key = os.environ.get("BATCHIN_API_KEY", "").strip()
    if not api_key:
        print("BATCHIN_API_KEY not set; skipping live API request.")
        return 0

    with BatchIn(api_key=api_key) as client:
        catalog = client.models.list()
        model_ids = [item.get("id") for item in catalog.get("data", []) if isinstance(item, dict)]
        print("Available catalog models:", model_ids[:5])
        target_model = "deepseek-v4.1-flash" if "deepseek-v4.1-flash" in model_ids else model_ids[0]
        completion = client.chat.completions.create(
            model=target_model,
            messages=[{"role": "user", "content": "Say hello in five words."}],
            max_tokens=32,
        )
        print("Response:", completion["choices"][0]["message"]["content"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
