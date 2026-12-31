# BatchIn

**A single OpenAI- and Anthropic-compatible API gateway for coding agents and developers running frontier open-weight & multimodal models (`kimi-k3.1-pro`, `glm-5.4`, `glm-5.3`, `glm-5.3-flash`, `deepseek-v4-pro`, `deepseek-v4.1-flash`, `qwen3.8-max`, `qwen3.8-flash`, `kling-v3`), with USD billing, optional Ed25519 signed usage receipts, an MCP server, and local agent resilience tooling.**

[![CI](https://img.shields.io/github/actions/workflow/status/aw3703/batchin-public/ci.yml?branch=main&label=CI%20Monorepo%20Gate&style=flat-square)](https://github.com/aw3703/batchin-public/actions/workflows/ci.yml)
[![Glama MCP Score](https://glama.ai/mcp/servers/aw3703/batchin-public/badges/score.svg)](https://glama.ai/mcp/servers/aw3703/batchin-public)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-aw3703-batchin-public-e665c6da/badge.svg)](https://www.tensorblock.co/mcp/servers/github-aw3703-batchin-public-e665c6da)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=flat-square)](LICENSE)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-6BA539?style=flat-square&logo=openapiinitiative&logoColor=white)](https://api.batchin.tech/openapi.json)

[Quickstart](#quickstart) · [Standalone Local Tools (No API Key)](#standalone-open-source-tools-no-api-key) · [Agent Skills](#agent-skills) · [Public Model Catalog](#public-model-catalog) · [Signed Receipts](#signed-usage-receipts-vaas) · [MCP Server](#mcp-server) · [Packages](#packages-in-this-monorepo)

---

## Quickstart

Point any OpenAI- or Anthropic-compatible client (Claude Code, Cline, Roo Code, Cursor, OpenHands, or the official SDKs) at `api.batchin.tech`—no SDK rewrite needed. See [`docs/integrations/coding-clients.md`](docs/integrations/coding-clients.md) and [`examples/agent-configs/`](examples/agent-configs/).

### 1. Run your first request (OpenAI Python SDK)

```python
from openai import OpenAI

client = OpenAI(
    base_url="https://api.batchin.tech/v1",
    api_key="bi_live_...",
)

resp = client.chat.completions.create(
    model="deepseek-v4.1-flash",
    messages=[{"role": "user", "content": "Write a lock-free ring buffer in Rust."}],
)
print(resp.choices[0].message.content)
```

### 2. Or use it directly with Claude Code / Anthropic Messages API

```bash
export ANTHROPIC_BASE_URL="https://api.batchin.tech"
export ANTHROPIC_API_KEY="bi_live_..."
export ANTHROPIC_MODEL="kimi-k3.1-pro"
```

### 3. Standalone Open-Source Tools (No API Key)

Use BatchIn's open-source agent infrastructure packages locally with **any** LLM provider (OpenAI, Anthropic, Ollama, vLLM, or BatchIn) and zero account required:

- **`@batchin/json-auto-healer` / `batchin-json-auto-healer`** ([`packages/json-auto-healer`](packages/json-auto-healer)): Zero-token deterministic string-aware PDA JSON / tool-call repair engine in TypeScript & Python with a 100-fixture test suite (`tests/fixtures/pathological_json_100.json`).
- **`batchin-resilience`** ([`packages/resilience-python`](packages/resilience-python)): Zero-dependency Python toolkit implementing **RFC-0002 Hedged TTFT Dual-Dispatch** stream racing (`HedgedClient`, `race_hedged_streams`), **Local ZDR Prompt Guard** (`batchin-guard` CLI & library for scanning/redacting API keys, JWTs, AWS/GitHub tokens, emails, SSNs, and Luhn-valid credit cards), **Streaming Reasoning Splitter** (`split_reasoning`, `ReasoningStreamParser`), and **Thread-Safe Session Budget Guard** (`SessionBudgetGuard`, `estimate_tokens`).
- **`batchin-batch-tools`** ([`packages/batch-tools-python`](packages/batch-tools-python)): Zero-dependency Python Batch API JSONL toolkit (`batchin-batch` CLI & library) to validate JSONL envelopes/uniqueness, shard large jobs by count or byte limits, and estimate pre-flight token & USD cost offline.
- **Offline Ed25519 Receipt Signer & Verifier (RFC-0001)** ([`packages/vaas-sdk-python`](packages/vaas-sdk-python), [`packages/vaas-sdk-ts`](packages/vaas-sdk-ts)): Issue and verify RFC 8032 Ed25519 inference receipts and evidence bundles completely offline across both Python and TypeScript (`node:crypto`).
- **Zero-Dependency Local Eval** ([`benchmarks/altdata-sample`](benchmarks/altdata-sample)): Run the physical-world system-identification harness in ~4s with zero dependencies:

```bash
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent reference   # 10/10 baseline
```

### Agent Skills

Install the included local Agent Skills (`llm-json-healer`, `zdr-secret-guard`, `batch-jsonl-validator`, `batchin-gateway`) directly into Claude Code, Codex CLI, Cursor, or Antigravity:

```bash
npx skills add aw3703/batchin-public
```

---

## Public Model Catalog

Public catalog models and current BatchIn USD PAYG rates (live entitlements and updated rates come from [`GET https://api.batchin.tech/v1/models`](https://api.batchin.tech/v1/models)):

| Model ID | Modality | Context | Protocols | BatchIn PAYG (USD) | Typical Use |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `kimi-k3.1-pro` | Text | 1M | OpenAI + Anthropic | `$0.48 / $2.40` per 1M | Long-horizon agentic coding & reasoning |
| `glm-5.4` | Text | 1M | OpenAI + Anthropic | `$0.55 / $1.75` per 1M | Loop Transformer · 128K output coding |
| `glm-5.3` | Text | 256K | OpenAI + Anthropic | `$0.155 / $0.485` per 1M | Balanced agent workflows & structured tool use |
| `glm-5.3-flash` | Text | 128K | OpenAI + Anthropic | `$0.038 / $0.125` per 1M | Ultra-low-cost classification & fast routing |
| `deepseek-v4-pro` | Text | 1M | OpenAI + Anthropic | `$0.45 / $1.35` per 1M | DeepSeek reasoning & SWE coding flagship |
| `deepseek-v4.1-flash` | Text | 1M | OpenAI + Anthropic | `$0.072 / $0.288` per 1M | High-throughput worker & test loops |
| `qwen3.8-max` | Text | 256K | OpenAI + Anthropic | `$0.95 / $2.85` per 1M | Generalist reasoning & multilingual code |
| `qwen3.8-flash` | Text | 256K | OpenAI + Anthropic | `$0.060 / $0.240` per 1M | Low-latency structured extraction |
| `kling-v3` | Video | Video | Multimodal API | `$0.0632 / video second` | Production video generation |

> Live JSON catalog & pricing: [`https://api.batchin.tech/v1/models`](https://api.batchin.tech/v1/models) · OpenAPI spec: [`https://api.batchin.tech/openapi.json`](https://api.batchin.tech/openapi.json) · Error codes: [`docs/error-taxonomy.md`](docs/error-taxonomy.md)

---

## Signed Usage Receipts (VaaS)

When you need an auditable record of what model ran and what tokens were billed, BatchIn can attach a cryptographically signed **RFC 8032 Ed25519 receipt & evidence bundle** (`batchin.canonical-json.v1`) to billable executions.

- Verify receipts completely offline with zero network calls using [`packages/vaas-sdk-ts`](packages/vaas-sdk-ts), [`packages/vaas-sdk-python`](packages/vaas-sdk-python), or the CLI in [`packages/cli-ts`](packages/cli-ts).

---

## MCP Server

Connect IDE and desktop agents to BatchIn's model catalog, status checks, and receipt verification through the Model Context Protocol server in [`packages/mcp-server`](packages/mcp-server).

<a href="https://glama.ai/mcp/servers/aw3703/batchin-public">
  <img width="380" height="200" src="https://glama.ai/mcp/servers/aw3703/batchin-public/badges/card.svg" alt="BatchIn MCP server" />
</a>

---

## Physics & Control Eval (BatchIn-AltData Sample)

To help teams detect silent quantization, model swaps, or reasoning regressions on multi-step numerical tasks, [`benchmarks/altdata-sample`](benchmarks/altdata-sample) packages a pure-Python (stdlib-only) reinforcement-learning / system-identification harness (`cstr-kinetics-public`, `compositional-ode-public`) on demo seeds `1001–1005`.

```bash
# Verify built-in bounds locally (no API key, ~4s):
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent reference   # 10/10 (no-oracle Nelder-Mead)

uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent naive       # 0/10  (fixed heuristic)
```

Full pilot runs, Wilson 95% confidence intervals, adapters (`OpenEnv`, `verifiers`, `Inspect AI`), and known limitations live in [`benchmarks/altdata-sample/README.md`](benchmarks/altdata-sample/README.md), [`LEADERBOARD.md`](benchmarks/altdata-sample/LEADERBOARD.md), and [`ANTI_CHEAT_SECURITY.md`](benchmarks/altdata-sample/ANTI_CHEAT_SECURITY.md).

---

## Packages in This Monorepo

| Package | Path | Description |
| :--- | :--- | :--- |
| JSON Auto-Healer (TS / Py) | [`packages/json-auto-healer`](packages/json-auto-healer) | Zero-token string-aware PDA JSON repair engine + 100 fixture cases |
| Resilience, Reasoning & Budget Guard (Py) | [`packages/resilience-python`](packages/resilience-python) | Zero-dependency RFC-0002 hedged racing, local ZDR guard (`batchin-guard`), reasoning splitter, & budget caps |
| Batch JSONL Tools (Py) | [`packages/batch-tools-python`](packages/batch-tools-python) | Zero-dependency Batch API JSONL validator, sharder, & pre-flight cost estimator (`batchin-batch`) |
| Agent Skills | [`skills/`](skills) | Standard `SKILL.md` skills (`llm-json-healer`, `zdr-secret-guard`, `batch-jsonl-validator`, `batchin-gateway`) for `npx skills add` |
| TypeScript SDK | [`packages/sdk-ts`](packages/sdk-ts) | Typed OpenAI-compatible BatchIn client with SSE streaming |
| Python SDK | [`packages/sdk-python`](packages/sdk-python) | Async/sync Python client & LangChain adapter |
| Vercel AI SDK Provider | [`packages/ai-sdk`](packages/ai-sdk) | Drop-in `doGenerate`/`doStream` adapter for Vercel AI SDK |
| MCP Server | [`packages/mcp-server`](packages/mcp-server) | Model Context Protocol server for IDE agents |
| CLI | [`packages/cli-ts`](packages/cli-ts) | Diagnostics, quotes, traces, and online/offline VaaS verification |
| VaaS SDK (TS / Py) | [`packages/vaas-sdk-ts`](packages/vaas-sdk-ts), [`packages/vaas-sdk-python`](packages/vaas-sdk-python) | Offline RFC 8032 Ed25519 receipt signer & verifier (RFC-0001) |
| AltData Eval Sample | [`benchmarks/altdata-sample`](benchmarks/altdata-sample) | Zero-dependency physics/control eval & adapters (`altdata-eval`) |

## Citation

If you use **BatchIn-AltData**, our receipt verification packages, or the MCP server in research or evaluation pipelines, use GitHub's **"Cite this repository"** button (powered by [`CITATION.cff`](CITATION.cff)).

## License

Apache-2.0. See [LICENSE](LICENSE).
