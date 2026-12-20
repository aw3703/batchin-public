# BatchIn-AltData Public Sample — Community Leaderboard

Compare **open-weight models**, **closed-weight flagships**, **quantization tiers (`FP16` / `FP8` / `Q4`)**, and **custom agent harnesses** on reproducible, zero-dependency physical-world system identification (`seeds 1001–1005`).

> **Why submit here?** Every run prints a deterministic `Transcript SHA-256` digest and Wilson 95% confidence intervals. Anyone can verify whether a quantized checkpoint or inference provider silently degrades multi-step scientific reasoning.

## Verified Baselines (`seeds 1001–1005`)

| Model / Agent | Harness / Quant | `cstr-kinetics-public` | `compositional-ode-public` | Total | Wilson 95% CI | Transcript SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`reference` (no-oracle Nelder-Mead)** | Built-in (`run_eval.py`) | 5/5 (100.0%) | 5/5 (100.0%) | **10/10 (100.0%)** | `[72.2%, 100.0%]` | `sha256:008055a7...5e11` |
| **`naive` (fixed heuristic)** | Built-in (`run_eval.py`) | 0/5 (0.0%) | 0/5 (0.0%) | **0/10 (0.0%)** | `[0.0%, 27.8%]` | `sha256:5dcee061...5a11` |

---

## Community Model Submissions

*(Open a PR adding your row below, or submit via the [Benchmark Result Issue Form](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml)!)*

| Model / Checkpoint | Provider / Runtime | Quant / Harness | `cstr-kinetics-public` | `compositional-ode-public` | Total | Wilson 95% CI | Transcript SHA-256 | Contributor |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| *Your model here* | *Ollama / vLLM / API* | *FP8 / Q4 / ReAct* | `?/5` | `?/5` | `?/10` | `—` | `sha256:...` | `@you` |

---

## How to Run & Submit in 3 Steps

1. **Run the zero-dependency evaluation against any OpenAI- or Anthropic-compatible endpoint (Ollama, vLLM, OpenRouter, BatchIn, DeepSeek, etc.):**
   ```bash
   python3 benchmarks/altdata-sample/run_eval.py \
     --agent openai \
     --base-url http://localhost:11434/v1 \
     --model qwen3.8:latest \
     --out runs/qwen3.8-q4.jsonl
   ```
2. **Copy the Markdown summary row and `Transcript SHA-256`** printed at the end of the run.
3. **Submit your score** by either:
   - Forking [`aw3703/batchin-public`](https://github.com/aw3703/batchin-public) and opening a PR updating this table, **or**
   - Opening a 1-click [Benchmark Result Issue](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml) (no fork needed).
