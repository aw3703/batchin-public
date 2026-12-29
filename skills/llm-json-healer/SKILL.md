---
name: llm-json-healer
description: >-
  Deterministically repair truncated, markdown-fenced, or malformed LLM JSON and
  tool-call outputs offline with zero LLM tokens and sub-millisecond latency
  using @batchin/json-auto-healer (TypeScript and Python).
---

# LLM JSON Auto-Healer (Zero-Token Deterministic Repair)

Use this skill whenever an LLM completion or tool call fails `JSON.parse` / `json.loads` due to context-window truncation, markdown fences, conversational preambles, unquoted keys, single quotes, trailing/missing commas, or omitted required JSON Schema properties.

## Quick Local Usage (Zero API Keys, Zero Dependencies)

### Python
```python
from packages.json_auto_healer.src.healer import auto_heal_json

result = auto_heal_json(raw_llm_output, schema=optional_json_schema)
if result.ok:
    data = result.parsed
```

### TypeScript / JavaScript
```ts
import { autoHealJson } from "@batchin/json-auto-healer";

const result = autoHealJson(rawLlmOutput, optionalJsonSchema);
if (result.ok) {
  console.log(result.parsed, result.fixes, result.latencyMs);
}
```

## Verify Against the 100 Pathological Case Benchmark

```bash
python3 packages/json-auto-healer/tests/benchmark.py
npm --workspace @batchin/json-auto-healer test
```

## Guardrails
- Always inspect `result.fixes` and `result.schema_errors` before trusting patched default values on critical financial or state-mutating tool calls.
- Runs 100% offline with linear-time fence scanning (no ReDoS, zero network calls).
