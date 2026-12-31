# @batchin/json-auto-healer

> Deterministic, zero-token Pushdown Automaton (PDA) JSON repair engine in TypeScript and Python for LLM tool calls and structured outputs.

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](../../LICENSE)
[![Fixture Suite](https://img.shields.io/badge/Fixture_Suite-100_Cases-brightgreen.svg)](tests/fixtures/pathological_json_100.json)
[![Tokens](https://img.shields.io/badge/LLM_Tokens_Consumed-0-purple.svg)](#-why-it-matters)

---

## Why It Matters

When building autonomous agents and structured extraction pipelines with open-weight frontier models (`deepseek-v4-pro`, `deepseek-v4.1-flash`, `kimi-k3.1-pro`, `glm-5.4`, `qwen3.8-max`), downstream `JSON.parse` / `json.loads` calls can still fail on:

1. **Context Cutoffs**: Output abruptly terminates mid-string, mid-escape (`\`), mid-key, or deep inside nested containers.
2. **Conversational Prose & Fences**: Preamble text, markdown fences (` ```json ... ``` `), or trailing conversational postscripts after balanced JSON.
3. **Syntax Defects**: Unquoted object keys, single-quoted keys/values, unescaped double quotes inside values, and trailing or missing commas — repaired with a **string-aware lexer** so URLs, colons, and keywords inside string values stay intact.
4. **Schema Type Checks & Default Injection**: Rejects container type mismatches cleanly while optionally injecting schema defaults for missing required object keys.

---

## Included Benchmark Suite (100 Fixture Cases)

Run the deterministic local fixture suite directly (`tests/fixtures/pathological_json_100.json`):
- 40 Context-window cutoffs at arbitrary character offsets
- 20 Conversational preambles and markdown fences
- 20 Syntax defects (unescaped quotes, unquoted keys, illegal commas)
- 20 Truncated agent tool calls requiring JSON Schema default injection

---

## Quick Start

### TypeScript / JavaScript

```typescript
import { autoHealJson } from "@batchin/json-auto-healer";

const truncatedRaw = `Here is the response:
\`\`\`json
{
  title: "The "Fast" Inference Gateway",
  status: 'active',
  metrics: {
    models: ["deepseek-v4-pro", "qwen3.8-max",
`;

const result = autoHealJson(truncatedRaw);
if (result.ok) {
  console.log(result.parsed, result.fixes);
}
```

### Python (Zero Dependencies)

```python
from batchin_json_healer import auto_heal_json

raw = """```json
{"action": "deploy_cluster", "params": {"nodes": 4, "region": "us-east"
"""

result = auto_heal_json(raw)
print(result.ok, result.parsed)
```

---

## Running Tests & Benchmarks Locally

```bash
# TypeScript tests
npm --workspace packages/json-auto-healer test

# Python tests & 100-fixture benchmark
python3 packages/json-auto-healer/tests/benchmark.py
python3 -m pytest -q packages/json-auto-healer/tests
```
