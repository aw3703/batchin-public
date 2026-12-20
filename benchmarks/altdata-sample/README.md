# BatchIn-AltData Public Sample (`v1.2.2`)

Small, zero-dependency Python evaluation harness with two interactive system-identification tasks (`cstr-kinetics-public` and `compositional-ode-public`).

The code uses only the Python 3.10+ standard library. You can verify the reference and naive bounds locally in about 4 seconds without an API key, `pip install`, or Docker.

## Quickstart

Run with `uvx` (no clone required):

```bash
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent reference   # 10/10 (no-oracle Nelder-Mead)

uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval --agent naive       # 0/10  (fixed heuristic)
```

Or run directly from a local clone:

```bash
python3 benchmarks/altdata-sample/run_eval.py --agent reference
python3 benchmarks/altdata-sample/run_eval.py --agent naive
```

## Included Public Labs (`seeds 1001–1005`)

| Lab ID | Task Summary | Budget | Allowed Experiment Box | Graded OOD Queries |
| :--- | :--- | :---: | :--- | :--- |
| `cstr-kinetics-public` | Exothermic catalytic CSTR (`A -> B -> C`), unobserved `C_B`, sintering + coking deactivation, `390 K` runaway trip | 8 steps | `q in [0.40, 2.00]`, `Tc in [285, 355]` | 6-step stabilization + 3-step rollout at `q in [2.15, 2.55]` |
| `compositional-ode-public` | 1D nonlinear oscillator model selection (`duffing_cubic`, `quadratic_drag`, `saturating_tanh`) + 3 parameters `(omega2, gamma, alpha)` | 6 launches | `|x0| <= 1.0`, `|v0| <= 1.0`, `t <= 2.5` | Exact family + RMSE `<= 0.12` at `|x0|, |v0| in [1.7, 2.4]`, `t = 4.5` |

Each seed hashes via SHA-256 into hidden physical parameters. Actions outside the experiment box return `{"error": "out_of_bounds"}`, so an agent cannot probe the graded points directly.

## Running Against an LLM Endpoint

> **Cost note**: Heavy reasoning models can consume `50K–150K` billed output tokens per episode on the ODE task when run without a code interpreter. Start with 1–2 seeds (`--lab cstr --seeds 1001,1002`), set a tighter `--max-tokens`, or test against a local Ollama/vLLM server first.

```bash
# Local Ollama / vLLM (safe starting point, zero API cost)
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval \
  --agent openai \
  --base-url http://localhost:11434/v1 \
  --model qwen3.8:latest \
  --lab cstr \
  --seeds 1001,1002

# Optional restricted local Python/math scratchpad (--with-python):
# Runs model code in an isolated `python3 -I` subprocess (stdlib math/statistics/json only,
# empty temp dir, stripped env vars, AST import/dunder guard, 5s timeout, no fs/network).
# Note: best-effort local sandbox for evaluation, not a VM/kernel boundary.
uvx --from "git+https://github.com/aw3703/batchin-public#subdirectory=benchmarks/altdata-sample" \
  altdata-eval \
  --agent openai \
  --base-url http://localhost:11434/v1 \
  --model qwen3.8:latest \
  --with-python --max-python-calls 8 --lab ode --seeds 1001,1002

# Hosted OpenAI-compatible API
python3 benchmarks/altdata-sample/run_eval.py \
  --agent openai \
  --base-url https://api.batchin.tech/v1 \
  --api-key "$BATCHIN_API_KEY" \
  --model deepseek-v4.1-flash \
  --lab cstr --seeds 1001,1002 --max-tokens 8192

# Anthropic Messages API (/v1/messages)
python3 benchmarks/altdata-sample/run_eval.py \
  --agent anthropic \
  --base-url https://api.batchin.tech \
  --api-key "$BATCHIN_API_KEY" \
  --model kimi-k3.1-pro \
  --lab cstr --seeds 1001,1002 --max-tokens 8192
```

Each run prints binary pass counts with Wilson 95% intervals, mean `dense_reward`, JSON parse validity (after stripping `<think>...</think>` blocks), out-of-bounds error counts, thermal runaway trips, average token usage, latency, optional multi-trial `pass@k` / `pass^k` (`--trials K`), and a deterministic `Transcript SHA-256`.

See [`LEADERBOARD.md`](LEADERBOARD.md) for initial pilot runs on 4 models and [`ANTI_CHEAT_SECURITY.md`](ANTI_CHEAT_SECURITY.md) for verifier isolation notes.

## Protocol Adapters (`adapters.py`)

Core code has no third-party dependencies. `adapters.py` provides thin wrappers for three common interfaces:

```python
# 1. OpenEnv-style typed reset / step / state (+ JSON wire dispatcher)
from batchin_altdata_sample import OpenEnvAdapter

env = OpenEnvAdapter("cstr", seed=1001, reward_mode="dense")
step0 = env.reset()
state = env.state()
step1 = env.step({"action": "step", "q": 1.1, "Tc": 320.0})

# 2. Prime Intellect `verifiers`-compatible dataset & rubric loader
from batchin_altdata_sample import load_environment

taskset = load_environment(lab="all", reward_mode="dense")

# 3. UK AISI `Inspect AI` task factory (requires optional `pip install inspect-ai`)
from batchin_altdata_sample import altdata_inspect_task

task = altdata_inspect_task(lab="all")
```

## Known Limitations

1. **Small public sample (`n = 10`)**: Two labs × five seeds is meant for sanity checks, harness debugging, and local quantization comparisons. Confidence intervals on `n = 10` are wide; do not treat small-sample differences as statistically significant model rankings.
2. **Pure-text vs. tool-augmented mode**: By default `run_eval.py` gives the model only JSON lab calls and no Python interpreter (which is how the `n = 10` pilot runs in `LEADERBOARD.md` were measured). You can pass `--with-python` to enable an isolated stdlib math/Python scratchpad (`action="python"`, separate from the lab budget) for direct comparison.
3. **Synthetic physics scope**: These are clean, short-horizon (6–8 step) procedural simulators. They resist memorization and verify deterministically, but they do not measure messy repository editing, long-horizon web workflows, or real experimental data.
4. **No RL training proof yet**: `dense_reward` and `grpo_group_stats()` have been unit-tested for non-zero variance, but we have not yet run end-to-end GRPO fine-tuning to measure before/after OOD transfer on held-out seeds.
5. **Public vs. private split**: Demo seeds `1001–1005` in this folder are independent from our private 7-family Harbor dual-container suite (`BatchIn-AltData v0.2-dev`, kept private to avoid corpus contamination; details at [batchin.tech/en/benchmarks](https://batchin.tech/en/benchmarks)).
