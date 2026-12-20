# BatchIn-AltData Public Sample (`v1.2.1`)

Standalone, zero-dependency, anti-replay **first-principles physics, control, and quantization-fidelity** evaluation & RLVR harness for LLM agents.

- **Zero dependencies & 1-line `uvx` run**: Pure Python 3.10+ standard library (no `pip install`, no Docker, no API key required to verify bounds in ~4 seconds).
- **Built for quantization & multi-turn agent diagnostics**: Reports binary pass rate (Wilson 95% CI), smooth GRPO **`dense_reward`**, **JSON validity %** (safely stripping `<think>...</think>` reasoning blocks), **out-of-bounds domain violations**, **390 K thermal runaway trips**, **token & latency Pareto metrics**, and multi-trial **`pass@k` / `pass^k`** (`--trials K`).
- **2026 RLVR Ecosystem Interop**: Built-in adapters in [`adapters.py`](adapters.py) for **Meta/HF `OpenEnv`** (`reset`/`step`/`state` + JSON dispatcher), **Prime Intellect `verifiers`** (`load_environment`), and **UK AISI `Inspect AI`** (`altdata_inspect_task`).
- **Anti-Cheat & IP Boundary**: Read [`ANTI_CHEAT_SECURITY.md`](ANTI_CHEAT_SECURITY.md). This directory contains 2 standalone public labs on independent demo seeds (`1001–1005`); the full **7-family Harbor dual-container blind suite** (`107/107` no-oracle solvable, `0/106` naive) stays held out at [batchin.tech/en/benchmarks](https://batchin.tech/en/benchmarks).

## 1-Line Quickstart (No Clone, No API Key)

```bash
# 1. Verify no-oracle solvability (10/10, dense=1.000) in ~4s
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent reference

# 2. Verify naive baseline floor (0/10, dense=0.423)
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent naive
```

Or from a local clone without `uv`:

```bash
python3 benchmarks/altdata-sample/run_eval.py --agent reference
python3 benchmarks/altdata-sample/run_eval.py --agent naive
```

## Included Public Labs (`seeds 1001–1005`)

| Lab ID | Physics & Control Task | Budget | Experiment Domain | OOD Eval Domain |
| :--- | :--- | :---: | :--- | :--- |
| `cstr-kinetics-public` | Exothermic catalytic CSTR (`A -> B -> C`) with unobserved intermediate `C_B`, dual catalyst deactivation (sintering + coking), and `390 K` thermal runaway trip | 8 irreversible steps | `q in [0.40, 2.00]`, `Tc in [285, 355]` | 6-step stabilization + 3-step rollout at `q in [2.15, 2.55]` |
| `compositional-ode-public` | 1D nonlinear oscillator model selection (`duffing_cubic`, `quadratic_drag`, `saturating_tanh`) + 3 continuous parameters `(omega2, gamma, alpha)` | 6 noisy launches | `|x0| <= 1.0`, `|v0| <= 1.0`, `t <= 2.5` | Exact family + RMSE `<= 0.12` at `|x0|, |v0| in [1.7, 2.4]`, `t = 4.5` |

### Verified Solvability Bounds (`seeds 1001–1005`)

| Agent | `cstr-kinetics-public` | `compositional-ode-public` | Total | Wilson 95% CI | Dense Mean | Transcript SHA-256 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `reference` (no-oracle Nelder-Mead) | 5/5 (100.0%) | 5/5 (100.0%) | **10/10 (100.0%)** | `[72.2%, 100.0%]` | **1.000** | `sha256:008055a7...5e11` |
| `naive` (fixed heuristic) | 0/5 (0.0%) | 0/5 (0.0%) | **0/10 (0.0%)** | `[0.0%, 27.8%]` | 0.423 | `sha256:5dcee061...5a11` |

## Evaluate Any Local Quantization or Hosted LLM

```bash
# Local Ollama / vLLM with 3 trials per seed (prints pass@1, pass@3, pass^3, JSON OK %, OOB errors, trips, tokens)
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval \
  --agent openai \
  --base-url http://localhost:11434/v1 \
  --model qwen3.8:latest \
  --trials 3 \
  --out runs/qwen3.8-q4.jsonl \
  --json-summary runs/qwen3.8-q4.summary.json

# Hosted OpenAI-compatible API with Zero Data Retention header
python3 benchmarks/altdata-sample/run_eval.py \
  --agent openai \
  --base-url https://api.batchin.tech/v1 \
  --api-key "$BATCHIN_API_KEY" \
  --model deepseek-v4.1-flash \
  --zdr

# Anthropic Messages API (/v1/messages)
python3 benchmarks/altdata-sample/run_eval.py \
  --agent anthropic \
  --base-url https://api.batchin.tech \
  --api-key "$BATCHIN_API_KEY" \
  --model kimi-k3.1-pro
```

## Protocol Adapters (`OpenEnv`, `verifiers`, `Inspect AI`)

```python
# 1. Meta/HF OpenEnv-style typed reset / step / state (+ JSON wire dispatcher)
from batchin_altdata_sample import OpenEnvAdapter

env = OpenEnvAdapter("cstr", seed=1001, reward_mode="dense")
step0 = env.reset()
state = env.state()
step1 = env.step({"action": "step", "q": 1.1, "Tc": 320.0})

# 2. Prime Intellect `verifiers`-compatible loader + GRPO collapse diagnostics
from batchin_altdata_sample import load_environment

taskset = load_environment(lab="all", reward_mode="dense")
# taskset.dataset -> ready for vf-eval / GRPO rollouts; taskset.evaluate_group(...)

# 3. UK AISI `Inspect AI` task factory (requires optional `pip install inspect-ai`)
from batchin_altdata_sample import altdata_inspect_task

task = altdata_inspect_task(lab="all")
```

## Community Leaderboard & Private 7-Family Harbor Suite

- **Submit a model or quantization result**: Add a row to [`LEADERBOARD.md`](LEADERBOARD.md), reply in [Discussion #17](https://github.com/aw3703/batchin-public/discussions/17), or use the [1-click Benchmark Result Issue Form](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml).
- **B2B / Frontier Lab Evaluation**: For a blinded 1-family **Harbor dual-container evaluation pack** from our held-out 7-family suite (`BatchIn-AltData v0.2-dev`), see [`ANTI_CHEAT_SECURITY.md`](ANTI_CHEAT_SECURITY.md) or email **`hello@batchin.tech`**.
