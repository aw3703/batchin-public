# Anti-Cheat, Verifier Hardening & Anti-Replay Specification

Static benchmarks saturate and container-based agent evaluations routinely suffer from **reward hacking**, **grader crashes**, and **privilege escalation** between agent and verifier code. This document specifies the verification guarantees shared across the **BatchIn-AltData Public Sample** (`benchmarks/altdata-sample`) and the **Held-Out 7-Family Harbor Suite** (`BatchIn-AltData v0.2-dev`).

---

## 1. Mathematical & Experimental Anti-Replay Guarantees

| Threat Vector | Mitigation in BatchIn-AltData | Automated Proof |
| :--- | :--- | :--- |
| **Memorized static Q&A** | Every seed hashes (`SHA-256`) into a fresh set of continuous hidden physical parameters and discrete structural laws (`576` disjoint compositional ODE worlds in the full suite). | Changing `--seeds` generates unseen worlds deterministically. |
| **Direct probing of test queries** | Strict **out-of-distribution (OOD) domain wall**: experimental actions outside the allowed operating box (`q in [0.40, 2.00]` in CSTR; `|x0|, |v0| <= 1.0, t <= 2.5` in Oscillator) are hard-rejected with `{"error": "out_of_bounds"}`. All graded OOD queries lie strictly outside that box. | Enforced by `test_strict_ood_separation_and_zero_spoilers`. |
| **Prompt leakage / hidden spoilers** | Lab briefs expose only known physical constants, noise scales, safety limits, and action schemas — never latent rates, hidden law labels, or ground-truth rollouts. | Automated string/value non-leak assertions over `json.dumps(env.brief())`. |
| **Unsolvable or noisy broken tasks** | Every lab ships a **no-oracle reference solver** consuming only `brief()` + noisy `act()` observations (`10/10 = 100%` on public demo seeds; `107/107 = 100%` on the held-out 7-family suite) and a fixed heuristic floor (`0/10` public; `0/106` held-out). | Reproducible locally in ~4s via `altdata-eval --agent reference` and `--agent naive`. |
| **GRPO zero-variance group collapse** | Binary pass/fail stays `0/0` across early RLVR rollouts. Every lab exposes canonical binary `reward` (`0.0 | 1.0`) alongside continuous `dense_reward` (`[0.0, 0.95]` partial credit, reserving `1.0` strictly for full pass) so reward shaping cannot be exploited to reach `1.0` without actually passing. | Verified by `test_rlvr_step_reset_and_grpo_dense_reward`. |

---

## 2. Verifier & Container Hardening (Held-Out Harbor Suite)

Lessons from late-2025/2026 container-eval red-team disclosures (including symlink/permission privilege escalations and malformed-submission grader crashes) are built directly into our Harbor dual-container exporter:

1. **Privilege-Separated Dual-Process Architecture**
   - The agent runs unprivileged in its workspace and communicates with the sealed physics/verifier daemon exclusively over a Unix domain socket (`/run/altdata/env.sock`).
   - Hidden physics parameters, ground-truth OOD rollouts, and grading logic live inside a sealed verifier root inaccessible to the agent user.
2. **Symlink & Path-Escape Defense**
   - Submission inspection verifies `not p.is_symlink() and p.is_file() and p.resolve().parent == app_real` before reading or setting permissions, eliminating symlink-to-host / verifier-file `chmod` escalation vectors.
3. **Isolated Verifier Runtime & Bounded Wire Payloads**
   - Verifier subprocesses launch under `python3 -I` (isolated mode: ignores user site-packages and `PYTHONPATH` injection) with `cwd=SEALED_ROOT` and an explicit environment variable allowlist.
   - Socket requests enforce a strict `1 MB` payload ceiling (`MAX_REQ_BYTES`) to prevent memory exhaustion or log-flooding denial-of-service.
4. **Crash-Proof Defensive Grading**
   - All lab graders validate `isinstance(submission, dict)` and coerce/guard malformed lists, strings, `NaN`/`Inf`, and missing keys to clean `0.0` grades rather than unhandled `AttributeError` or `TypeError` exceptions.
5. **Reasoning-Trace Safe Parsing & Deterministic Audit Digests**
   - The CLI runner strips `<think>...</think>` / `<thought>...</thought>` / `<reasoning>...</reasoning>` blocks before scanning JSON actions, preventing false `invalid_json` penalties on frontier thinking models.
   - Every run emits a deterministic `Transcript SHA-256` computed over canonical episode records (explicitly excluding wall-clock latency), Wilson 95% confidence intervals, JSON validity rate, out-of-bounds violation count, thermal runaway trips, and multi-trial `pass@k` / `pass^k` stability (`--trials K`).

---

## 3. IP & Contamination Boundary

- **Public Sample (`benchmarks/altdata-sample`)**: Standalone 2-lab pure-Python subset using independent demo seeds (`1001–1005`), Apache-2.0 licensed, safe for public leaderboards, local quantization sweeps, and open RLVR hub testing.
- **Held-Out Blind Suite (`BatchIn-AltData v0.2-dev`)**: 7 procedural labs (3D/2D occluded rigid-body vision, 576-world compositional ODEs, CSTR dual-control, noncanonical sheath mechanics, opaque reactor & fluid-thermal industrial plants) kept strictly private to prevent pretraining contamination.

To request a blinded 1-family Harbor container sample for evaluation or RLVR licensing, contact **`hello@batchin.tech`** or visit [batchin.tech/en/benchmarks](https://batchin.tech/en/benchmarks).
