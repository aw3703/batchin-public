# BatchIn

**A single OpenAI- and Anthropic-compatible API gateway for coding agents and developers running frontier open-weight & multimodal models (`Kimi K3.1 Pro`, `Kimi K3.2 Flash`, `GLM-5.4`, `DeepSeek-V4`, `GPT-6.3 Astra`, `Qwen3.8`), with USD billing, optional signed usage receipts, an MCP server, and a local model-consistency eval.**

[![CI](https://img.shields.io/github/actions/workflow/status/aw3703/batchin-public/ci.yml?branch=main&label=CI%20Monorepo%20Gate&style=flat-square)](https://github.com/aw3703/batchin-public/actions/workflows/ci.yml)
[![Glama MCP Score](https://glama.ai/mcp/servers/aw3703/batchin-public/badges/score.svg)](https://glama.ai/mcp/servers/aw3703/batchin-public)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-aw3703-batchin-public-e665c6da/badge.svg)](https://www.tensorblock.co/mcp/servers/github-aw3703-batchin-public-e665c6da)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=flat-square)](LICENSE)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-6BA539?style=flat-square&logo=openapiinitiative&logoColor=white)](https://api.batchin.tech/openapi.json)

[Quickstart](#quickstart) · [Standalone Local Tools (No API Key)](#standalone-open-source-tools-no-api-key) · [Agent Skills](#agent-skills) · [Supported Models](#supported-models) · [Signed Receipts](#signed-usage-receipts-vaas) · [MCP Server](#mcp-server) · [Packages](#packages-in-this-monorepo)

---

## Quickstart

Point any OpenAI- or Anthropic-compatible client (Claude Code, Cline, Roo Code, Cursor, OpenHands, or the standard SDKs) at `api.batchin.tech`—no SDK rewrite needed.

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

Ready-to-copy configs for Claude Code, Cursor, Windsurf, and MCP live in [`examples/agent-configs/`](examples/agent-configs/).

### 3. Standalone Open-Source Tools (No API Key)

You can use BatchIn's open-source agent infrastructure packages locally with **any** LLM provider (OpenAI, Anthropic, Ollama, vLLM, or BatchIn) and zero account required:

- **`@batchin/json-auto-healer`** ([`packages/json-auto-healer`](packages/json-auto-healer)): Zero-token deterministic LLM JSON / tool-call repair engine in TypeScript & Python (`100/100` pass rate on pathological truncation/fence/syntax fixtures, `< 0.05ms` median latency).
- **`batchin-resilience`** ([`packages/resilience-python`](packages/resilience-python)): Zero-dependency Python toolkit implementing **RFC-0002 Hedged TTFT Dual-Dispatch** stream racing plus **Local ZDR Prompt Guard** (`batchin-guard` CLI & library for scanning/redacting API keys, JWTs, AWS/GitHub tokens, emails, SSNs, and Luhn-valid credit cards before prompts leave your machine).
- **Offline Ed25519 Receipt Signer & Verifier (RFC-0001)** ([`packages/vaas-sdk-python`](packages/vaas-sdk-python)): Issue and verify cryptographically signed inference receipts locally for self-hosted Ollama/vLLM gateways or compliance audits.
- **Zero-Dependency Local Eval** ([`benchmarks/altdata-sample`](benchmarks/altdata-sample)): Run the physical-world system-identification harness in ~4s with zero dependencies:

```bash
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent reference   # 10/10 baseline
```

### Agent Skills

Install the included local Agent Skills (`llm-json-healer`, `zdr-secret-guard`, `batchin-gateway`) directly into Claude Code, Codex CLI, Cursor, or Antigravity:

```bash
npx skills add aw3703/batchin-public
```

---

## Supported Models

BatchIn focuses on open-source frontier models billed in USD, with secondary compatibility routing for closed-weight models so existing integrations do not break.

| Model ID | Lab | Context | Protocols | BatchIn PAYG (USD / 1M Input / Output) | Typical Use |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `kimi-k3.1-pro` | Moonshot AI | 1M | OpenAI + Anthropic | `$0.98 / $4.90` | Long-horizon agentic coding & 3D reasoning |
| `kimi-k3.2-flash` | Moonshot AI | 1M | OpenAI + Anthropic | `$0.14 / $0.56` | Fast 1M-context reasoning & tool loops |
| `glm-5.4` | Zhipu / Z.ai | 1M | OpenAI + Anthropic | `$0.84 / $2.64` | Loop Transformer · 128K output full-stack dev |
| `deepseek-v4-pro` | DeepSeek | 1M | OpenAI + Anthropic | `$0.196 / $0.392` | MIT · SWE-bench reasoning & tool-use workloads |
| `deepseek-v4.1-flash` | DeepSeek | 1M | OpenAI + Anthropic | `$0.063 / $0.252` | MIT · Fast, low-cost worker & test loops |
| `qwen3.8-max` | Alibaba Qwen | 256K | OpenAI + Anthropic | `$1.267 / $3.808` | Generalist reasoning & multilingual code |
| `qwen3.8-flash` | Alibaba Qwen | 256K | OpenAI + Anthropic | `$0.060 / $0.240` | Apache-2.0 · Low-latency structured extraction |
| `gpt-6.3-astra` | OpenAI | 256K | OpenAI + Anthropic | `$1.75 / $7.00` | Analytical flagship compatibility route |
| `claude-opus-5.6` / `claude-sonnet-5.6` | Anthropic | 200K | OpenAI + Anthropic | `$2.10/$10.50` · `$1.05/$5.25` | Frontier architecture & agentic coding routes |
| `kling-v3` | Kuaishou | Video | Multimodal API | Per-second | Production video generation |

> Live JSON catalog & pricing: [`https://api.batchin.tech/v1/models`](https://api.batchin.tech/v1/models) · OpenAPI spec: [`https://api.batchin.tech/openapi.json`](https://api.batchin.tech/openapi.json)

---

## Signed Usage Receipts (VaaS)

When you need an auditable record of what model ran and what tokens were billed, BatchIn can attach a cryptographically signed **RFC 8032 Ed25519 receipt** (Verifiable AI as a Service, or VaaS) to billable executions.

- Verify receipts offline with zero network calls using [`packages/vaas-sdk-ts`](packages/vaas-sdk-ts), [`packages/vaas-sdk-python`](packages/vaas-sdk-python), or the CLI in [`packages/cli-ts`](packages/cli-ts).

---

## MCP Server

Connect IDE and desktop agents to BatchIn's model catalog, status checks, and receipt verification through the Model Context Protocol server in [`packages/mcp-server`](packages/mcp-server).

<a href="https://glama.ai/mcp/servers/aw3703/batchin-public">
  <img width="380" height="200" src="https://glama.ai/mcp/servers/aw3703/batchin-public/badges/card.svg" alt="BatchIn MCP server" />
</a>

---

## Physics & Control Eval (BatchIn-AltData Sample)

To help teams detect silent quantization, model swaps, or reasoning regressions on multi-step numerical tasks, [`benchmarks/altdata-sample`](benchmarks/altdata-sample) packages a small, pure-Python (stdlib-only) reinforcement-learning / system-identification harness (`cstr-kinetics-public`, `compositional-ode-public`) on demo seeds `1001–1005`.

```bash
# Verify built-in bounds locally (no API key, ~4s):
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent reference   # 10/10 (no-oracle Nelder-Mead)

uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent naive       # 0/10  (fixed heuristic)

# Run against local Ollama or any OpenAI-compatible endpoint (add --with-python for an isolated math scratchpad):
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent openai --base-url http://localhost:11434/v1 --model qwen3.8:latest --lab cstr --seeds 1001,1002
```

- **What is included**: Strict out-of-distribution (OOD) experiment bounds, reasoning-trace (`<think>`) JSON extraction, SSE streaming, `--concurrency`, `--trials K` (`pass@k` / `pass^k`), optional isolated Python math scratchpad (`--with-python`), Wilson 95% CIs, deterministic `Transcript SHA-256`, and zero-dependency adapters in [`adapters.py`](benchmarks/altdata-sample/adapters.py) for `OpenEnv`, Prime Intellect `verifiers` (`load_environment`), and UK AISI `Inspect AI`.
- **Initial Pilot Runs (`n = 10`, complete 10/10 runs, plain JSON loop, no Python interpreter)** — full notes, confidence intervals, and caveats in [`LEADERBOARD.md`](benchmarks/altdata-sample/LEADERBOARD.md) and [`ANTI_CHEAT_SECURITY.md`](benchmarks/altdata-sample/ANTI_CHEAT_SECURITY.md):

| Model / Agent | `cstr-kinetics-public` | `compositional-ode-public` | Total | Dense Mean | JSON OK | Avg Tokens |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `reference` (no-oracle Nelder-Mead) | 5/5 (100%) | 5/5 (100%) | 10/10 (100%) | 1.000 | n/a | 0 |
| `kimi-k3.1-pro` | 3/5 (60%) | 1/5 (20%) | 4/10 (40%) | 0.473 | 95.0% | 142,314 |
| `glm-5.4` | 2/5 (40%) | 0/5 (0%) | 2/10 (20%) | 0.253 | 94.9% | 88,887 |
| `deepseek-v4.1-flash` | 1/5 (20%) | 0/5 (0%) | 1/10 (10%) | 0.382 | 94.4% | 140,816 |
| `naive` (fixed heuristic) | 0/5 (0%) | 0/5 (0%) | 0/10 (0%) | 0.423 | n/a | 0 |

  *Note: An additional run of `gpt-6.2-sol` completed 5/10 episodes (passing 2/5: CSTR seed `1001` and ODE seed `1003` with `RMSE = 0.00203`; `100%` valid JSON, `51,724` avg tokens) and hit `HTTP 504` timeouts on the remaining 5 episodes during the final submit turn, so it is omitted from the complete-run table above.*

- **Caveats to keep in mind**: `n = 10` has overlapping 95% confidence intervals (pilot check, not a model ranking); pure-text ODE fitting without `--with-python` burns `50K–150K` tokens per episode on reasoning models; and synthetic physics simulators do not replace real software or wet-lab evaluations. See [`benchmarks/altdata-sample/README.md`](benchmarks/altdata-sample/README.md#known-limitations).
- **Private 7-Family Harbor Suite (`BatchIn-AltData v0.2-dev`)**: Kept private to reduce training-corpus leakage (7 procedural physics/vision/industrial control labs, `107/107` no-oracle reference, `0/106` naive, Harbor dual-container isolation). Contact `hello@batchin.tech` for access details.

---

## Packages in This Monorepo

| Package | Path | Description |
| :--- | :--- | :--- |
| JSON Auto-Healer (TS / Py) | [`packages/json-auto-healer`](packages/json-auto-healer) | Zero-token deterministic LLM JSON / tool-call repair engine + 100 pathological fixtures |
| Resilience & ZDR Guard (Py) | [`packages/resilience-python`](packages/resilience-python) | Zero-dependency RFC-0002 hedged TTFT stream racing + local PII/secret prompt scanner (`batchin-guard`) |
| Agent Skills | [`skills/`](skills) | Standard `SKILL.md` skills (`llm-json-healer`, `zdr-secret-guard`, `batchin-gateway`) for `npx skills add` |
| TypeScript SDK | [`packages/sdk-ts`](packages/sdk-ts) | Typed OpenAI-compatible BatchIn client |
| Python SDK | [`packages/sdk-python`](packages/sdk-python) | Async/sync Python client for BatchIn |
| Vercel AI SDK Provider | [`packages/ai-sdk`](packages/ai-sdk) | Drop-in provider for Vercel AI SDK |
| MCP Server | [`packages/mcp-server`](packages/mcp-server) | Model Context Protocol server for IDE agents |
| CLI | [`packages/cli-ts`](packages/cli-ts) | Command-line diagnostics & receipt verification |
| VaaS SDK (TS / Py) | [`packages/vaas-sdk-ts`](packages/vaas-sdk-ts), [`packages/vaas-sdk-python`](packages/vaas-sdk-python) | Offline Ed25519 receipt signer & verifier (RFC-0001) |
| AltData Eval Sample | [`benchmarks/altdata-sample`](benchmarks/altdata-sample) | Zero-dependency physics/control eval & `OpenEnv`/`verifiers`/`Inspect AI` adapters (`altdata-eval`) |
| Contracts | [`packages/contracts`](packages/contracts) | Shared JSON schemas & API contracts |

## Citation

If you use **BatchIn-AltData**, our receipt verification packages, or the MCP server in research or evaluation pipelines, use GitHub's **"Cite this repository"** button (powered by [`CITATION.cff`](CITATION.cff)).

## License

Apache-2.0. See [LICENSE](LICENSE).
