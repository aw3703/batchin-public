# BatchIn-AltData Public Sample — Community Leaderboard

Compare **open-weight models**, **closed-weight flagships**, **quantization tiers (`FP16` / `FP8` / `Q4_K_M`)**, and **custom agent harnesses** on reproducible, zero-dependency physical-world system identification (`seeds 1001–1005`).

> **Why submit here?** Every run prints Wilson 95% CIs, continuous GRPO `dense_reward`, JSON validity %, out-of-bounds errors, 390 K thermal runaway trips, token usage, multi-trial `pass@k` / `pass^k`, and a deterministic `Transcript SHA-256`. Anyone can verify whether a quantized checkpoint or inference provider silently degrades multi-step scientific reasoning.

## Verified Baselines & Live Frontier Results (`seeds 1001–1005`, Pure-Text Tool Loop)

*All live LLM runs below were executed on 2026-12-19 with `altdata-eval --agent openai --temperature 0.0 --max-tokens 16384` (SSE streaming, pure multi-turn JSON, **no Python code-interpreter tool**). Upstream proxy timeouts are strictly counted in the pass-rate denominator.*

| Rank | Model / Agent | License / Harness | `cstr-kinetics-public` | `compositional-ode-public` | Total | Wilson 95% CI | Dense Mean | JSON OK | OOB | Trips | Avg Tokens | Transcript SHA-256 |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| — | **`reference`** (no-oracle Nelder-Mead) | Built-in (`altdata-eval`) | 5/5 (100.0%) | 5/5 (100.0%) | **10/10 (100.0%)** | `[72.2%, 100.0%]` | **1.000** | n/a | 0 | 0 | 0 | `sha256:008055a7...5e11` |
| **1** | **`kimi-k3.1-pro`** | Moonshot AI · Open-Weight | **3/5 (60.0%)** | **1/5 (20.0%)** | **4/10 (40.0%)** | `[16.8%, 68.7%]` | **0.473** | 95.0% | 0 | 0 | 142,314 | `sha256:90478f9f...9944` |
| **2** | **`gpt-6.2-sol`**¹ | Closed-Weight Frontier | 1/5 (20.0%) | **1/5 (20.0%)** | **2/10 (20.0%)** | `[5.7%, 51.0%]` | 0.360 | **100.0%** | 0 | 0 | **51,724** | `sha256:5c258a12...dfe2` |
| **3** | **`glm-5.4`** | Zhipu / Z.ai · Open-Weight | 2/5 (40.0%) | 0/5 (0.0%) | **2/10 (20.0%)** | `[5.7%, 51.0%]` | 0.253 | 94.9% | 0 | 0 | 88,887 | `sha256:eb5503ff...b8d2` |
| **4** | **`deepseek-v4.1-flash`** | DeepSeek · MIT (Fast) | 1/5 (20.0%)² | 0/5 (0.0%) | **1/10 (10.0%)** | `[1.8%, 40.4%]` | **0.382** | 94.4% | 1 | 0 | 140,816 | `sha256:abe357bb...d8a6` |
| — | **`naive`** (fixed heuristic) | Built-in (`altdata-eval`) | 0/5 (0.0%) | 0/5 (0.0%) | **0/10 (0.0%)** | `[0.0%, 27.8%]` | 0.423 | n/a | 0 | 0 | 0 | `sha256:5dcee061...5a11` |

> ¹ `gpt-6.2-sol` hit upstream proxy `HTTP 504` on 5/10 episodes (hidden reasoning buffers before first token); counting strictly in the denominator gives `2/10 (20.0%)` overall (`2/5 = 40.0%` on completed episodes, with lowest ODE RMSE `0.00203` on `seed=1003` and lowest token footprint).
> ² `deepseek-v4.1-flash` completed all 5/5 CSTR submissions with **highest CSTR `dense_reward` mean (`0.763`)** (`0.834`, `1.000`, `0.679`, `0.652`, `0.649`), illustrating why smooth `dense_reward` prevents GRPO zero-variance collapse on near-miss rollouts.

### Key Empirical Findings (Dec 2026)

1. **Crisp separation without saturation**: In pure multi-turn text mode, frontier models span **10%–40%** (`kimi-k3.1-pro` 40%, `gpt-6.2-sol` 20%, `glm-5.4` 20%, `deepseek-v4.1-flash` 10%) vs. `100%` no-oracle solvable and `0%` naive floor.
2. **The "16K Reasoning Runaway" on Nonlinear ODEs**: On `compositional-ode-public`, heavy CoT reasoning models (`glm-5.4`, `deepseek-v4.1-flash`, `kimi-k3.1-pro`) frequently hit the `16,384`-token cap on a single turn attempting to mentally fit 42 noisy ODE points, burning `89K–157K` tokens/episode until exhausting `max_turns` (`no_submission_within_turn_limit`). Only `kimi-k3.1-pro` (`seed=1003`, `rmse=0.03578`) and `gpt-6.2-sol` (`seed=1003`, `rmse=0.00203`) solved an ODE seed purely in text.
3. **Challenge for the community**: Can a **Python code-interpreter harness**, an **MCP tool loop**, or a **local Ollama/vLLM quantization (`FP8` vs `Q4_K_M`)** beat `4/10`? Submit your run below!

---

## Community Model & Quantization Submissions

*(Open a PR adding your row below, reply in [Discussion #17](https://github.com/aw3703/batchin-public/discussions/17), or submit via the [1-click Benchmark Result Issue Form](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml)!)*

| Model / Checkpoint | Provider / Runtime | Quant / Harness | Total | Dense Mean | JSON OK | OOB | Trips | Transcript SHA-256 | Contributor |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| *Your model here* | *Ollama / vLLM / API* | *FP8 / Q4 / Code-Exec* | `?/10` | `0.???` | `??%` | `?` | `?` | `sha256:...` | `@you` |

---

## How to Run & Submit in 3 Steps

1. **Run in 1 command via `uvx` (no clone required) against Ollama, vLLM, OpenRouter, DeepSeek, BatchIn, or Anthropic:**
   ```bash
   uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
     altdata-eval \
     --agent openai \
     --base-url http://localhost:11434/v1 \
     --model qwen3.8:latest \
     --concurrency 4 \
     --out runs/qwen3.8-q4.jsonl
   ```
2. **Copy the Markdown summary row and `Transcript SHA-256`** printed at the end of the run.
3. **Submit your score** by either:
   - Replying in [Discussion #17](https://github.com/aw3703/batchin-public/discussions/17),
   - Opening a 1-click [Benchmark Result Issue](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml) (no fork needed), **or**
   - Forking [`aw3703/batchin-public`](https://github.com/aw3703/batchin-public) and opening a PR updating this table.
