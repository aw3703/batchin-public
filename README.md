<div align="center">

```
 ____        _       _     ___
| __ )  __ _| |_ ___| |__ |_ _|_ __
|  _ \ / _` | __/ __| '_ \ | || '_ \
| |_) | (_| | || (__| | | || || | | |
|____/ \__,_|\__\___|_| |_|___|_| |_|
```

# BatchIn

### Open-Source Model Gateway · AltData Physics/RLVR Sample · VaaS Ed25519 Receipts · MCP Server

[![CI](https://img.shields.io/github/actions/workflow/status/aw3703/batchin-public/ci.yml?branch=main&label=CI%20Monorepo%20Gate&style=for-the-badge)](https://github.com/aw3703/batchin-public/actions/workflows/ci.yml)
[![Glama MCP Score](https://glama.ai/mcp/servers/aw3703/batchin-public/badges/score.svg)](https://glama.ai/mcp/servers/aw3703/batchin-public)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=for-the-badge)](LICENSE)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-6BA539?style=for-the-badge&logo=openapiinitiative&logoColor=white)](https://api.batchin.tech/openapi.json)

<a href="https://glama.ai/mcp/servers/aw3703/batchin-public">
  <img width="380" height="200" src="https://glama.ai/mcp/servers/aw3703/batchin-public/badges/card.svg" alt="BatchIn MCP server" />
</a>

[**AltData Benchmarks**](https://batchin.tech/en/benchmarks) · [**Pilot Results**](benchmarks/altdata-sample/LEADERBOARD.md) · [**Verification Notes**](benchmarks/altdata-sample/ANTI_CHEAT_SECURITY.md) · [**Glama MCP**](https://glama.ai/mcp/servers/aw3703/batchin-public) · [**Model Catalog**](https://batchin.tech/en/models) · [**VaaS Verifier**](https://batchin.tech/en/verify)

</div>

---

## BatchIn-AltData Public Sample (Zero-Dependency Physics & Control Eval)

[`benchmarks/altdata-sample`](benchmarks/altdata-sample) is a small, pure-Python (stdlib only) evaluation harness containing two interactive system-identification labs (`cstr-kinetics-public`, `compositional-ode-public`) on demo seeds `1001–1005`.

Verify the built-in bounds locally in ~4 seconds (no clone, no API key, no Docker):

```bash
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent reference   # 10/10 (no-oracle Nelder-Mead)

uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent naive       # 0/10  (fixed heuristic)

# Example against local Ollama (start with 2 seeds before larger sweeps):
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent openai --base-url http://localhost:11434/v1 --model qwen3.8:latest --lab cstr --seeds 1001,1002
```

- **What is included**: Strict out-of-distribution (OOD) experiment bounds, reasoning-trace (`<think>`) JSON extraction, SSE streaming, `--concurrency`, `--trials K` (`pass@k` / `pass^k`), Wilson 95% CIs, deterministic `Transcript SHA-256`, and zero-dependency adapters in [`adapters.py`](benchmarks/altdata-sample/adapters.py) for `OpenEnv`, Prime Intellect `verifiers` (`load_environment`), and UK AISI `Inspect AI`.
- **Initial Pilot Runs (`n = 10`, complete 10/10 runs, plain JSON loop, no Python interpreter)** — full notes, confidence intervals, and caveats in [`LEADERBOARD.md`](benchmarks/altdata-sample/LEADERBOARD.md):

| Model / Agent | `cstr-kinetics-public` | `compositional-ode-public` | Total | Dense Mean | JSON OK | Avg Tokens |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `reference` (no-oracle Nelder-Mead) | 5/5 (100%) | 5/5 (100%) | 10/10 (100%) | 1.000 | n/a | 0 |
| `kimi-k3.1-pro` | 3/5 (60%) | 1/5 (20%) | 4/10 (40%) | 0.473 | 95.0% | 142,314 |
| `glm-5.4` | 2/5 (40%) | 0/5 (0%) | 2/10 (20%) | 0.253 | 94.9% | 88,887 |
| `deepseek-v4.1-flash` | 1/5 (20%) | 0/5 (0%) | 1/10 (10%) | 0.382 | 94.4% | 140,816 |
| `naive` (fixed heuristic) | 0/5 (0%) | 0/5 (0%) | 0/10 (0%) | 0.423 | n/a | 0 |

  *Note: An additional run of `gpt-6.2-sol` completed 5/10 episodes (passing 2/5: CSTR seed `1001` and ODE seed `1003` with `RMSE = 0.00203`; `100%` valid JSON, `51,724` avg tokens) and hit `HTTP 504` timeouts on the remaining 5 episodes during the final submit turn, so it is omitted from the complete-run table above.*

- **Caveats to keep in mind**: `n = 10` has overlapping 95% confidence intervals (pilot check, not a model ranking); pure-text ODE fitting without a Python REPL burns `50K–150K` tokens per episode on reasoning models; and synthetic physics simulators do not replace real software or wet-lab evaluations. See [`benchmarks/altdata-sample/README.md`](benchmarks/altdata-sample/README.md#known-limitations) and [`ANTI_CHEAT_SECURITY.md`](benchmarks/altdata-sample/ANTI_CHEAT_SECURITY.md).
- **Private 7-Family Harbor Suite (`BatchIn-AltData v0.2-dev`)**: Kept private to reduce training-corpus leakage (7 procedural physics/vision/industrial control labs, `107/107` no-oracle reference, `0/106` naive, Harbor dual-container isolation). Details at [`batchin.tech/en/benchmarks`](https://batchin.tech/en/benchmarks) or `hello@batchin.tech`.

---

## Why BatchIn?

Coding agents (**Claude Code**, **Cline**, **Roo Code**, **Cursor**, **OpenHands**) burn millions of tokens on long-horizon planning and tool loops. **BatchIn** provides a single, verifiable USD-billed API gateway focused on **open-source frontier models** with native **OpenAI (`/v1/chat/completions`, `/v1/responses`)** and **Anthropic (`/v1/messages`)** protocol compatibility:

- **Open-Source Frontier Focus (+ Closed-Weight Compatibility)**: First-class access to **Kimi K3.1 Pro**, **MiniMax-M4**, **GLM-5.4**, **DeepSeek-V4-Pro**, **DeepSeek-V4.1-Flash**, **Qwen3.8-Max**, and **Kling-v3**, with secondary compatibility routing for closed-weight models so existing integrations never break.
- **Drop-In Claude Code & Agent Harnesses**: Point `ANTHROPIC_BASE_URL` or `OPENAI_BASE_URL` to `api.batchin.tech`—no SDK rewrite required.
- **Verifiable AI as a Service (VaaS)**: Every billable execution emits a cryptographically signed **RFC 8032 Ed25519 receipt** verifiable via [`batchin.tech/en/verify`](https://batchin.tech/en/verify) or our open-source `vaas-sdk-ts` / `vaas-sdk-python` packages.
- **BatchIn-AltData Physical-World Benchmarks (`v0.2-dev Preview`)**: First-principles physical-world & industrial dual-control evaluation suite designed to detect silent quantization and model downgrades.

---

## Featured Open-Source Frontier Models

| Model ID | Lab | Context | Protocols | BatchIn PAYG (USD / 1M Input / Output) | Best For |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `kimi-k3.1-pro` | Moonshot AI | 1M | OpenAI + Anthropic | `$0.98 / $4.90` | Long-horizon agentic coding & 3D reasoning |
| `minimax-m4` | MiniMax | 1M | OpenAI + Anthropic | `$0.48 / $1.86` | 2.74T MoE natively multimodal orchestration |
| `glm-5.4` | Zhipu / Z.ai | 1M | OpenAI + Anthropic | `$0.84 / $2.64` | Loop Transformer · 128K output full-stack dev |
| `deepseek-v4-pro` | DeepSeek | 1M | OpenAI + Anthropic | `$0.196 / $0.392` | MIT · SWE-bench reasoning & tool-use workloads |
| `deepseek-v4.1-flash` | DeepSeek | 1M | OpenAI + Anthropic | `$0.063 / $0.252` | MIT · Ultra-fast, low-cost worker & test loops |
| `qwen3.8-max` | Alibaba Qwen | 256K | OpenAI + Anthropic | `$1.267 / $3.808` | Generalist reasoning & multilingual code |
| `qwen3.8-flash` | Alibaba Qwen | 256K | OpenAI + Anthropic | `$0.060 / $0.240` | Apache-2.0 · Low-latency structured extraction |
| `kling-v3` / `kling-v3-omni` | Kuaishou | Video | Multimodal API | Per-task | Production video generation |

> Live catalog & full pricing: [`https://api.batchin.tech/v1/models`](https://api.batchin.tech/v1/models) · [`https://batchin.tech/en/models`](https://batchin.tech/en/models)

---

## 30-Second Quickstart

### Claude Code / Anthropic Messages API
```bash
export ANTHROPIC_BASE_URL="https://api.batchin.tech"
export ANTHROPIC_API_KEY="bi_live_..."
export ANTHROPIC_MODEL="kimi-k3.1-pro"
```
See [`examples/agent-configs/claude-code.sh`](examples/agent-configs/claude-code.sh) and [`examples/agent-configs/`](examples/agent-configs/) for Cursor, Windsurf, and MCP configs.

### OpenAI Python SDK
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

---

## Packages in This Monorepo

| Package | Path | Description |
| :--- | :--- | :--- |
| AltData RLVR Sample | [`benchmarks/altdata-sample`](benchmarks/altdata-sample) | Zero-dependency OOD physics/control eval & `OpenEnv`/`verifiers`/`Inspect AI` adapters (`altdata-eval`) |
| TypeScript SDK | [`packages/sdk-ts`](packages/sdk-ts) | Typed OpenAI-compatible BatchIn client |
| Python SDK | [`packages/sdk-python`](packages/sdk-python) | Async/sync Python client for BatchIn |
| Vercel AI SDK Provider | [`packages/ai-sdk`](packages/ai-sdk) | Drop-in provider for Vercel AI SDK |
| MCP Server | [`packages/mcp-server`](packages/mcp-server) | Model Context Protocol server for IDE agents |
| CLI | [`packages/cli-ts`](packages/cli-ts) | Command-line diagnostics & receipt verification |
| VaaS SDK (TS / Py) | [`packages/vaas-sdk-ts`](packages/vaas-sdk-ts), [`packages/vaas-sdk-python`](packages/vaas-sdk-python) | Offline Ed25519 VaaS receipt verifier |
| Contracts | [`packages/contracts`](packages/contracts) | Shared JSON schemas & API contracts |

## Citation

If you use **BatchIn-AltData**, our VaaS receipt verification packages, or the MCP server in research or evaluation pipelines, use GitHub's **"Cite this repository"** button (powered by [`CITATION.cff`](CITATION.cff)).

## License

Apache-2.0. See [LICENSE](LICENSE).
