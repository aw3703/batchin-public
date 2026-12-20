# BatchIn-AltData Public Sample — Community Leaderboard

Compare **open-weight models**, **closed-weight flagships**, **quantization tiers (`FP16` / `FP8` / `Q4_K_M`)**, and **custom agent harnesses** on reproducible, zero-dependency physical-world system identification (`seeds 1001–1005`).

> **Why submit here?** Every run prints Wilson 95% CIs, continuous GRPO `dense_reward`, JSON validity %, out-of-bounds errors, 390 K thermal runaway trips, multi-trial `pass@k` / `pass^k`, and a deterministic `Transcript SHA-256`. Anyone can verify whether a quantized checkpoint or inference provider silently degrades multi-step scientific reasoning.

## Verified Baselines (`seeds 1001–1005`)

| Model / Agent | Harness / Quant | `cstr-kinetics-public` | `compositional-ode-public` | Total | Wilson 95% CI | Dense Mean | Transcript SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`reference` (no-oracle Nelder-Mead)** | Built-in (`altdata-eval`) | 5/5 (100.0%) | 5/5 (100.0%) | **10/10 (100.0%)** | `[72.2%, 100.0%]` | **1.000** | `sha256:008055a7...5e11` |
| **`naive` (fixed heuristic)** | Built-in (`altdata-eval`) | 0/5 (0.0%) | 0/5 (0.0%) | **0/10 (0.0%)** | `[0.0%, 27.8%]` | 0.423 | `sha256:5dcee061...5a11` |

---

## Community Model Submissions

*(Open a PR adding your row below, reply in [Discussion #17](https://github.com/aw3703/batchin-public/discussions/17), or submit via the [Benchmark Result Issue Form](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml)!)*

| Model / Checkpoint | Provider / Runtime | Quant / Harness | Total | Dense Mean | JSON OK | OOB | Trips | Transcript SHA-256 | Contributor |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| *Your model here* | *Ollama / vLLM / API* | *FP8 / Q4 / ReAct* | `?/10` | `0.???` | `??%` | `?` | `?` | `sha256:...` | `@you` |

---

## How to Run & Submit in 3 Steps

1. **Run in 1 command via `uvx` (no clone required) against Ollama, vLLM, OpenRouter, DeepSeek, BatchIn, or Anthropic:**
   ```bash
   uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
     altdata-eval \
     --agent openai \
     --base-url http://localhost:11434/v1 \
     --model qwen3.8:latest \
     --trials 3 \
     --out runs/qwen3.8-q4.jsonl
   ```
2. **Copy the Markdown summary row and `Transcript SHA-256`** printed at the end of the run.
3. **Submit your score** by either:
   - Replying in [Discussion #17](https://github.com/aw3703/batchin-public/discussions/17),
   - Opening a 1-click [Benchmark Result Issue](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml) (no fork needed), **or**
   - Forking [`aw3703/batchin-public`](https://github.com/aw3703/batchin-public) and opening a PR updating this table.
