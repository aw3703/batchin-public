---
name: zdr-secret-guard
description: >-
  Scan and redact API keys, cloud credentials, JWTs, and PII locally before
  prompts leave your machine, race hedged streaming LLM endpoints to cut P99
  TTFT tail latency (RFC-0002), and enforce per-request X-BatchIn-ZDR headers.
---

# Local ZDR Secret Guard & Hedged TTFT Racing

Use this skill when building coding agents, prompt pipelines, or multi-provider LLM gateways that must prevent accidental secret/PII leakage and reduce streaming tail latency. Works with **any** OpenAI, Anthropic, Ollama, vLLM, or BatchIn endpoint.

## 1. Offline Secret & PII Scanning (Zero Dependencies)

```bash
# Exit code 1 if leaked secrets (AWS, GitHub PAT, API keys, Bearer, JWT) are found
PYTHONPATH=packages/resilience-python/src python3 -m batchin_resilience.cli scan prompt.json

# Redact both PII (email, SSN, Luhn credit cards, phone) and secrets locally
PYTHONPATH=packages/resilience-python/src python3 -m batchin_resilience.cli redact prompt.json --pii --secrets
```

### Python Library API
```python
from batchin_resilience import PromptGuard, HedgedClient

guard = PromptGuard(redact_pii_enabled=True, redact_secrets_enabled=True, block_on_secret=False)
clean_payload, secret_findings = guard.process(request_payload)
```

## 2. Speculative Hedged Dual-Dispatch (RFC-0002)

Race primary and fallback streaming channels; cancel the slower channel immediately once the winner yields its first chunk:

```python
client = HedgedClient(speculative_timeout_seconds=1.2, cancel_loser=True)
result = await client.execute_stream(primary_factory, secondary_factory)
```

## 3. Per-Request Zero Data Retention on BatchIn Gateway

When routing through `https://api.batchin.tech`, pass `X-BatchIn-ZDR: true` to enforce metadata-only server logging and `Cache-Control: no-store`.
