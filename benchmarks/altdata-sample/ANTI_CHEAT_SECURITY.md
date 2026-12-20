# Verification Design, Container Isolation & Known Limits

This note documents how the public sample (`benchmarks/altdata-sample`) and the private 7-family Harbor suite (`BatchIn-AltData v0.2-dev`) separate agent execution from grading, and what these checks do and do not guarantee.

## 1. Domain Separation & Solvability Checks

- **Procedural world generation**: Each seed hashes via SHA-256 into hidden physical parameters (and discrete equation families in the ODE lab). Changing `--seeds` produces a different set of hidden parameters.
- **Hard experiment bounds**: Experimental actions outside the allowed operating domain (`q in [0.40, 2.00]` in CSTR; `|x0|, |v0| <= 1.0, t <= 2.5` in the oscillator lab) return `{"error": "out_of_bounds"}`. All graded evaluation queries sit strictly outside that box, verified by `test_strict_ood_separation_and_zero_spoilers`.
- **Zero-spoiler checks**: Automated tests verify that latent parameter values do not appear in the serialized `brief()`.
- **Solvability & floor checks**: Pure-Python Nelder-Mead reference solvers that read only `brief()` and noisy `act()` outputs score `10/10` on the public sample (`107/107` on the private 7-family suite), while fixed naive heuristics score `0/10` (`0/106` private).
- **Partial-credit reward ceiling**: `dense_reward` maps partial progress to `[0.0, 0.95]` and reserves `1.0` strictly for episodes that pass all binary criteria.

## 2. Verifier Isolation (Private Harbor Suite)

In the private 7-family Harbor exporter (`export_harbor.py`), the agent container does not share filesystem access with hidden parameters or grading code:

1. **Separate agent and verifier processes**: The agent communicates with a sealed physics/verifier daemon over a Unix domain socket (`/run/altdata/env.sock`).
2. **Symlink & path validation**: Before reading or changing permissions on submitted files, the verifier checks `not p.is_symlink() and p.is_file() and p.resolve().parent == app_real` to block symlink-based file disclosure or permission escalation.
3. **Isolated verifier invocation**: Verifier subprocesses run with `python3 -I` (ignoring user site-packages and `PYTHONPATH`), `cwd=SEALED_ROOT`, and an explicit environment variable allowlist.
4. **Payload limits & defensive grading**: Socket requests cap payload size at `1 MB`, and lab graders validate `isinstance(submission, dict)` so malformed lists, strings, or non-finite floats grade cleanly as `0.0` instead of crashing the verifier.
5. **Reproducible digests**: `run_eval.py` strips `<think>...</think>` blocks before extracting JSON actions and computes `Transcript SHA-256` over canonical episode records (excluding wall-clock latency).

## 3. What This Does Not Guarantee

- **Not a formal security proof**: Container isolation reduces common reward-hacking vectors (reading ground truth from disk, `PYTHONPATH` hijacking, symlink `chmod` tricks), but any Docker-based setup still depends on host kernel and runtime configuration.
- **Not a substitute for real-world benchmarks**: Procedural physics simulators have clean programmatic verifiers, which makes grading deterministic, but they do not test open-ended software engineering, noisy real-world APIs, or subjective judgment.
- **No external red-team audit**: The 22 audit rounds reported for the private suite are internal automated and manual checks, not an independent third-party security audit.

To inspect a blinded 1-family Harbor container pack from the private suite, contact `hello@batchin.tech`.
