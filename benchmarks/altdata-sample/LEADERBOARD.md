# BatchIn-AltData Public Sample — Pilot Results & Community Runs

Recorded runs on the 2-lab public sample (`seeds 1001–1005`). Every entry includes a deterministic `Transcript SHA-256` computed over the canonical episode log (excluding wall-clock latency).

## Initial Pilot Runs (2026-12-19, Complete 10/10 Runs, Plain JSON Loop)

All three complete LLM runs below used `altdata-eval --agent openai --temperature 0.0 --max-tokens 16384` over SSE streaming with **no Python interpreter or external calculator**.

> **Statistical & methodological caveats (read before comparing models)**
> - **Small sample (`n = 10`)**: Wilson 95% confidence intervals overlap across all models. This table is an initial pilot check, not a statistically significant ranking.
> - **Pure-text constraint**: Asking a model to fit a 3-parameter nonlinear ODE from 42 noisy points without a Python REPL mostly exposes reasoning-token exhaustion, not the ceiling of a tool-using agent. Pass `--with-python` to compare against an isolated stdlib math scratchpad.
> - **Token cost**: Running 10 seeds on heavy reasoning models consumed `890K–1.4M` billed tokens per model. Test with `--lab cstr --seeds 1001,1002` or a local model first.

| Model / Agent | Setup | `cstr-kinetics-public` | `compositional-ode-public` | Total | Wilson 95% CI | Dense Mean | JSON OK | OOB | Trips | Avg Tokens | Transcript SHA-256 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `reference` (Nelder-Mead) | Built-in, no-oracle | 5/5 (100%) | 5/5 (100%) | 10/10 (100%) | `[72.2%, 100.0%]` | 1.000 | n/a | 0 | 0 | 0 | `sha256:008055a7...5e11` |
| `kimi-k3.1-pro` | Open-weight, plain JSON | 3/5 (60%) | 1/5 (20%) | 4/10 (40%) | `[16.8%, 68.7%]` | 0.473 | 95.0% | 0 | 0 | 142,314 | `sha256:90478f9f...9944` |
| `glm-5.4` | Open-weight, plain JSON | 2/5 (40%) | 0/5 (0%) | 2/10 (20%) | `[5.7%, 51.0%]` | 0.253 | 94.9% | 0 | 0 | 88,887 | `sha256:eb5503ff...b8d2` |
| `deepseek-v4.1-flash`¹ | MIT, plain JSON | 1/5 (20%) | 0/5 (0%) | 1/10 (10%) | `[1.8%, 40.4%]` | 0.382 | 94.4% | 1 | 0 | 140,816 | `sha256:abe357bb...d8a6` |
| `naive` (fixed heuristic) | Built-in floor | 0/5 (0%) | 0/5 (0%) | 0/10 (0%) | `[0.0%, 27.8%]` | 0.423 | n/a | 0 | 0 | 0 | `sha256:5dcee061...5a11` |

¹ `deepseek-v4.1-flash` completed all 5/5 CSTR submissions with a CSTR `dense_reward` mean of `0.763` (`0.834`, `1.000`, `0.679`, `0.652`, `0.649`), despite passing only 1/5 on the strict binary threshold.

**Partial run note (`gpt-6.2-sol`)**: An additional pilot run of `gpt-6.2-sol` (`sha256:5c258a12...dfe2`) completed 5/10 episodes without timeout (passing `2/5`: CSTR seed `1001` and ODE seed `1003` with `RMSE = 0.00203`; `100.0%` valid JSON, `0` OOB errors, `0` trips, `51,724` avg tokens) and hit `HTTP 504` timeouts on the remaining 5 episodes during the final submit turn. Because only half of the episodes completed cleanly, it is listed here rather than in the complete-run table above.

### What Happened on `compositional-ode-public`

Inspecting the raw transcripts shows why `glm-5.4`, `deepseek-v4.1-flash`, and most seeds of `kimi-k3.1-pro` ended with `no_submission_within_turn_limit`: on several turns the model hit the `16,384`-token limit mid-derivation while trying to integrate a nonlinear ODE by hand, returning empty content (`output_truncated`). After 3 truncated turns, the episode hit `max_turns = max_actions + 3` before issuing `action="submit"`.

This is a useful reminder of two things: (1) pure-text benchmarks on numerical tasks heavily penalize verbose reasoning chains, and (2) comparing a plain JSON loop against `--with-python` on the same seeds is still an open experiment.

---

## Community Submissions

If you run a local quantization (`FP8` vs `Q4_K_M` on Ollama/vLLM), a different model, or `--with-python`, you can add a row via PR, [Discussion #17](https://github.com/aw3703/batchin-public/discussions/17), or the [Benchmark Result Issue Form](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml).

| Model / Checkpoint | Runtime / Provider | Quant / Harness | Total | Dense Mean | JSON OK | OOB | Trips | Transcript SHA-256 | Contributor |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| *(none submitted yet)* | — | — | — | — | — | — | — | — | — |

### Example Command (Local Ollama, Low Cost)

```bash
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval \
  --agent openai \
  --base-url http://localhost:11434/v1 \
  --model qwen3.8:latest \
  --with-python --lab cstr --seeds 1001,1002 \
  --out runs/qwen3.8.jsonl
```
