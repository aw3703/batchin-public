<div align="center">

```
 ____        _       _     ___
| __ )  __ _| |_ ___| |__ |_ _|_ __
|  _ \ / _` | __/ __| '_ \ | || '_ \
| |_) | (_| | || (__| | | || || | | |
|____/ \__,_|\__\___|_| |_|___|_| |_|
```

# BatchIn

### Verifiable Open-Source Model Gateway · OpenAI & Anthropic Dual-Protocol API · VaaS Execution Receipts

[![CI](https://img.shields.io/github/actions/workflow/status/aw3703/batchin-public/ci.yml?branch=main&label=CI%20Monorepo%20Gate&style=for-the-badge)](https://github.com/aw3703/batchin-public/actions/workflows/ci.yml)
[![Glama MCP Score](https://glama.ai/mcp/servers/aw3703/batchin-public/badges/score.svg)](https://glama.ai/mcp/servers/aw3703/batchin-public)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=for-the-badge)](LICENSE)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-6BA539?style=for-the-badge&logo=openapiinitiative&logoColor=white)](https://api.batchin.tech/openapi.json)

<a href="https://glama.ai/mcp/servers/aw3703/batchin-public">
  <img width="380" height="200" src="https://glama.ai/mcp/servers/aw3703/batchin-public/badges/card.svg" alt="BatchIn MCP server" />
</a>

[**Cloud Console**](https://batchin.tech) · [**Open-Source Model Catalog**](https://batchin.tech/en/models) · [**Glama MCP Inspector**](https://glama.ai/mcp/servers/aw3703/batchin-public) · [**AltData Benchmarks**](https://batchin.tech/en/benchmarks) · [**Verify VaaS Receipt**](https://batchin.tech/en/verify)

</div>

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

## BatchIn-AltData Physical-World Benchmark (`v0.2-dev Preview`)

Run the **standalone, zero-dependency public sample** ([`benchmarks/altdata-sample`](benchmarks/altdata-sample)) locally in ~4 seconds—**no API key or signup required**:

```bash
python3 benchmarks/altdata-sample/run_eval.py --agent reference  # 10/10 (100.0%) no-oracle solvable
python3 benchmarks/altdata-sample/run_eval.py --agent naive      # 0/10 (0.0%) baseline floor
# Or point at Ollama, vLLM, OpenRouter, DeepSeek, or BatchIn:
python3 benchmarks/altdata-sample/run_eval.py --agent openai --base-url http://localhost:11434/v1 --model qwen3.8:latest
```

- **Public Sample (`benchmarks/altdata-sample`)**: 2 pure-Python interactive labs (`cstr-kinetics-public`, `compositional-ode-public`) using independent demo seeds (`1001–1005`) with strict OOD evaluation separation, Wilson 95% CI reporting, SHA-256 transcript digests, and a Gymnasium / `verifiers`-style `AltDataSampleRLVREnv` exposing both canonical binary rewards and smooth `dense_reward` (`grpo_group_stats()`) to prevent GRPO zero-variance collapse.
- **Community Leaderboard**: Compare open-weight checkpoints, local quantizations (`FP16` / `FP8` / `Q4`), and custom agent harnesses in [`benchmarks/altdata-sample/LEADERBOARD.md`](benchmarks/altdata-sample/LEADERBOARD.md) or via the 1-click [Benchmark Result Issue Form](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml).
- **Full Held-Out Suite (`v0.2-dev Preview`)**: 7 procedural first-principles labs (3D/2D occluded rigid-body vision, 576-world SHA-256 disjoint compositional ODEs, catalytic CSTR dual-control, noncanonical sheath mechanics, opaque reactor & fluid-thermal industrial plants) · `107/107 (100%)` no-oracle solvable · `0/106 (0%)` naive baseline · Harbor privilege-separated dual-container isolation.
- **Live Preview & API**: [`https://batchin.tech/en/benchmarks`](https://batchin.tech/en/benchmarks) · [`GET https://api.batchin.tech/v1/benchmarks/altdata`](https://api.batchin.tech/v1/benchmarks/altdata)

---

## Packages in This Monorepo

| Package | Path | Description |
| :--- | :--- | :--- |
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
