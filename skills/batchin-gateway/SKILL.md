---
name: batchin-gateway
description: >-
  Configure coding agents for BatchIn dual-protocol OpenAI/Anthropic routing,
  connect the local stdio MCP server, and sign or verify RFC 8032 Ed25519
  inference receipts (RFC-0001) completely offline.
---

# BatchIn Gateway, MCP Server & Offline Ed25519 VaaS Receipts

Use this skill to route OpenAI- or Anthropic-compatible clients across open-source frontier models, wire up the BatchIn MCP server, or issue and verify cryptographic execution receipts offline (RFC-0001).

## 1. Offline RFC-0001 Receipt Signing & Verification (No API Key Required)

Self-hosted Ollama/vLLM gateways or auditors can both sign and verify Ed25519 receipts locally:

```python
from batchin_vaas import generate_keypair, sign_bundle, verify_bundle

priv_hex, pub_key = generate_keypair()
receipt, evidence = sign_bundle(
    record_id="rec_001",
    receipt_payload={"model": "deepseek-v4.1-flash", "total_tokens": 320},
    evidence_payload={"input_sha256": "...", "output_sha256": "..."},
    private_key_hex=priv_hex,
)
assert verify_bundle(receipt=receipt, evidence=evidence)["valid"] is True
```

## 2. Drop-In Dual-Protocol Routing

- **OpenAI SDK**: `base_url="https://api.batchin.tech/v1"`
- **Anthropic / Claude Code**: `ANTHROPIC_BASE_URL="https://api.batchin.tech"`
- **Live Model Catalog**: `https://api.batchin.tech/v1/models`

## 3. MCP Server Setup

See `packages/mcp-server/README.md` and `examples/agent-configs/` for ready-to-copy Claude Desktop, Cursor, and Windsurf configs.
