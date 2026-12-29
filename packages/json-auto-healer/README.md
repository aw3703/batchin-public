# @batchin/json-auto-healer

> Deterministic, sub-millisecond, zero-token JSON Auto-Healer & BNF Grammar Repair Engine for LLMs and autonomous agents.

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](../../LICENSE)
[![Pass Rate](https://img.shields.io/badge/Benchmark_Pass_Rate-100%25-brightgreen.svg)](tests/fixtures/pathological_json_100.json)
[![Tokens](https://img.shields.io/badge/LLM_Tokens_Consumed-0-purple.svg)](#-why-it-matters)
[![Latency](https://img.shields.io/badge/P50_Latency-0.005ms-blue.svg)](#-pathological-benchmark-results)

---

## ⚡ Why It Matters

When building autonomous agents and structured extraction pipelines, Large Language Models (including GPT-4o, Claude Sonnet 5.5, DeepSeek V4, and Qwen 3.8 Max) frequently fail with downstream `JSON.parse` exceptions due to:

1. **Context Cutoffs**: Output abruptly terminates mid-string, mid-key, or deep inside nested objects at token limits.
2. **Conversational Prose**: The model inserts preambles (`"Sure! Here is the JSON you requested:"`) or markdown codeblocks (````json ... ````).
3. **Syntax Defects**: Unquoted keys (`{status: "ok"}`), single quotes (`{'key': 'value'}`), unescaped double quotes (`{"title": "The "Pro" Edition"}`), trailing commas, or missing line commas.
4. **Missing Schema Fields**: Model omits required keys, crashing strict Pydantic / Zod validators.

### The Conventional Workaround (Costly & Slow):
Re-prompting the LLM to fix the JSON costs **~1,000–4,000 tokens** and introduces an extra **1.5s–4.0s of tail latency** per retry.

### The BatchIn Solution:
**Zero tokens, pure client-side deterministic FSM & regex AST repair executed in `< 0.02ms` with a 100.0% pass rate on pathological failure sets.**

---

## 📊 Pathological Benchmark Results (100 Real-World Cases)

Evaluated against 100 pathological broken JSON fixtures:
- 40 Context-window cutoffs at arbitrary character offsets
- 20 Conversational preambles and markdown fences
- 20 Severe syntax defects (unescaped quotes, unquoted keys, illegal commas)
- 20 Truncated agent tool calls requiring JSON Schema default injection

```text
================================================================================
   BatchIn Zero-Token JSON Auto-Healer - 100 Pathological Case Benchmark Suite
================================================================================
Loaded 100 pathological cases across 4 failure categories:
 - Context Length Truncation (40)
 - Markdown Fences & Prose Wrappers (20)
 - Syntax Defects (Single quotes, missing/trailing commas, unescaped quotes) (20)
 - Agent Tool Call Cutoffs & Schema Injections (20)

--------------------------------------------------------------------------------
 BENCHMARK RESULTS:
--------------------------------------------------------------------------------
 Standard JSON.parse Pass Rate : 10 / 100 (10.0%)
 Auto-Healer Pass Rate         : 100 / 100 (100.0%)
 Average Repair Latency        : 0.016 ms
 P50 Latency                   : 0.005 ms
 P95 Latency                   : 0.022 ms
 P99 Latency                   : 0.548 ms
 LLM Tokens Consumed           : 0 Tokens (100% Client-Side Deterministic)
--------------------------------------------------------------------------------
```

---

## 🚀 Quick Start

### TypeScript / JavaScript

```typescript
import { autoHealJson } from "@batchin/json-auto-healer";

// Simulated truncated LLM output
const truncatedRaw = `Sure! Here is the response:
\`\`\`json
{
  title: "The "Super" Fast Inference Gateway",
  status: 'active',
  metrics: {
    latency: 12.5,
    models: ["deepseek-v4-pro", "qwen3.8-max",
`;

const result = autoHealJson(truncatedRaw);

console.log(result.ok); // true
console.log(result.latencyMs); // 0.015 ms
console.log(result.parsed);
/*
{
  title: 'The "Super" Fast Inference Gateway',
  status: 'active',
  metrics: {
    latency: 12.5,
    models: ['deepseek-v4-pro', 'qwen3.8-max']
  }
}
*/
```

### Python (Zero Dependencies)

```python
from packages.json_auto_healer.src.healer import auto_heal_json

raw = """```json
{"action": "deploy_cluster", "params": {"nodes": 4, "region": "us-east"
"""

result = auto_heal_json(raw)
print(result.ok)         # True
print(result.latency_ms) # 0.021 ms
print(result.parsed)     # {'action': 'deploy_cluster', 'params': {'nodes': 4, 'region': 'us-east'}}
```

---

## 🧪 Running the Benchmark Locally

```bash
# Run TypeScript benchmark
npx tsx tests/benchmark.ts

# Run Python benchmark
python3 tests/benchmark.py
```
