# BatchIn-AltData Public Sample (`v1.0`)

Standalone, zero-dependency, interactive **first-principles physics and control** evaluation labs for LLM agents.

- **Zero dependencies**: Pure Python 3.10+ standard library (no `pip install`, no containers required to run).
- **Zero signup**: Run the built-in `--agent reference` (no-oracle system-identification solver) and `--agent naive` baseline locally in ~4 seconds, or point `--agent openai` / `--agent anthropic` at **any** endpoint (Ollama, vLLM, OpenRouter, DeepSeek, BatchIn, OpenAI, Anthropic).
- **Anti-contamination & anti-replay**: Every seed procedurally generates hidden physical parameters and strictly out-of-distribution (OOD) evaluation queries outside the allowed experimental domain.
- **Separate from the blind suite**: This directory contains 2 standalone public sample labs using independent demo seeds (`1001–1005`). The full **7-family Harbor dual-container blind-evaluation suite** (`v0.2-dev Preview`) remains held out at [batchin.tech/en/benchmarks](https://batchin.tech/en/benchmarks).

## Why This Exists

Static Q&A benchmarks saturate quickly and cannot easily catch silent quantization or model downgrades. Interactive system-identification labs require an agent to:
1. Choose informative experiments inside a bounded, noisy, sometimes irreversible domain.
2. Infer unobserved physical dynamics or latent parameters without peeking at hidden state.
3. Extrapolate strictly out-of-distribution (or stabilize a control target without tripping safety limits).

This makes it useful for comparing **quantization levels** (e.g., FP16 vs FP8 vs Q4 on Ollama/vLLM), **reasoning vs fast checkpoints**, and **provider fidelity**.

## Included Public Labs

| Lab ID | Physics & Control Task | Budget | Experiment Domain | OOD Eval Domain |
| :--- | :--- | :---: | :--- | :--- |
| `cstr-kinetics-public` | Exothermic catalytic CSTR (`A -> B -> C`) with unobserved intermediate `C_B`, dual catalyst deactivation (sintering + coking), and `390 K` thermal runaway trip | 8 irreversible steps | `q in [0.40, 2.00]`, `Tc in [285, 355]` | 6-step stabilization + 3-step rollout at `q in [2.15, 2.55]` |
| `compositional-ode-public` | 1D nonlinear oscillator model selection (`duffing_cubic`, `quadratic_drag`, `saturating_tanh`) + 3 continuous parameters `(omega2, gamma, alpha)` | 6 noisy launches | `|x0| <= 1.0`, `|v0| <= 1.0`, `t <= 2.5` | Exact family + RMSE `<= 0.12` at `|x0|, |v0| in [1.7, 2.4]`, `t = 4.5` |

## 5-Second Quickstart (No API Key Needed)

```bash
# 1. Verify no-oracle solvability (reference solver uses only brief() + noisy act() outputs)
python3 benchmarks/altdata-sample/run_eval.py --agent reference

# 2. Verify naive baseline floor
python3 benchmarks/altdata-sample/run_eval.py --agent naive
```

### Verified Reference Bounds (`seeds 1001–1005`)

| Agent | `cstr-kinetics-public` | `compositional-ode-public` | Total | Wilson 95% CI |
| :--- | :---: | :---: | :---: | :---: |
| `reference` (no-oracle Nelder-Mead) | 5/5 (100.0%) | 5/5 (100.0%) | **10/10 (100.0%)** | `[72.2%, 100.0%]` |
| `naive` (fixed heuristic) | 0/5 (0.0%) | 0/5 (0.0%) | **0/10 (0.0%)** | `[0.0%, 27.8%]` |

## Evaluate Any Live LLM or Local Model

```bash
# BatchIn (OpenAI-compatible) with Zero Data Retention header
python3 benchmarks/altdata-sample/run_eval.py \
  --agent openai \
  --base-url https://api.batchin.tech/v1 \
  --api-key "$BATCHIN_API_KEY" \
  --model deepseek-v4.1-flash \
  --zdr \
  --out runs/deepseek-v4.1-flash.jsonl

# Local Ollama / vLLM
python3 benchmarks/altdata-sample/run_eval.py \
  --agent openai \
  --base-url http://localhost:11434/v1 \
  --model qwen3.8:latest

# Anthropic Messages API (/v1/messages)
python3 benchmarks/altdata-sample/run_eval.py \
  --agent anthropic \
  --base-url https://api.batchin.tech \
  --api-key "$BATCHIN_API_KEY" \
  --model kimi-k3.1-pro
```

Each run prints a Markdown summary table with Wilson 95% confidence intervals and a deterministic `Transcript SHA-256` digest so results can be verified and compared across runs.

## Community Leaderboard & Submissions

Compare verified model, quantization (`FP16` / `FP8` / `Q4`), and agent-harness scores in [`LEADERBOARD.md`](LEADERBOARD.md):

- **Submit via PR**: Fork `aw3703/batchin-public` and add your row + `Transcript SHA-256` to [`LEADERBOARD.md`](LEADERBOARD.md).
- **1-Click Issue Submission**: Open a [Benchmark Result Submission](https://github.com/aw3703/batchin-public/issues/new?template=benchmark-result.yml) (no fork required).

## Forking & Extending (RLVR / GRPO Ready)

- **Gymnasium / `verifiers`-style RLVR loop**: Import `AltDataSampleRLVREnv` and `grpo_group_stats` from `envs.py` for zero-dependency `reset()` / `step()` rollouts exposing both canonical binary `reward` (`0.0 | 1.0`) and smooth `info["dense_reward"]` (`[0.0, 0.95]` partial credit, `1.0` only on pass) to avoid zero-variance GRPO group collapse.
- **Test a custom agent loop**: Subclass or import `CstrKineticsEnv` and `NonlinearOscillatorOodEnv` from `envs.py` (e.g., plug in a Python code-interpreter tool or MCP sandbox).
- **Add new seeds**: Pass `--seeds 2001,2002,2003,2004,2005` for fresh deterministic worlds.
- **Contribute a lab**: Fork this repo, implement `brief()`, `act()`, and `grade()` with strict OOD separation, and add a test to `test_altdata_sample.py`.
