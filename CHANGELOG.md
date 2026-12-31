# Changelog

All notable changes to the public BatchIn developer resources are documented here.

## 1.4.0 (2026-12-31)

- Fix production VaaS schema linkage in `batchin-vaas` (`evidence.get("record_signature") or evidence.get("signature")`), enforce non-empty `request_hash` / `response_hash` linkage, URL-encode `record_id`, and add `node:crypto` RFC 8032 Ed25519 signing/verification + offline `vaas-verify` CLI mode to `@batchin/vaas` with verified Python <-> TypeScript cross-language interoperability.
- Replace regex-based syntax passes in `@batchin/json-auto-healer` (TS & Python) with a single-pass string-aware Pushdown Automaton (PDA) lexer, add `batchin-json-auto-healer` Python packaging (`pyproject.toml`), handle dangling backslashes / trailing prose / array-vs-object schema checks, and pass all 100 pathological fixtures cleanly.
- Add `batchin-batch-tools` (`packages/batch-tools-python`) with zero-dependency offline JSONL validation, count/byte sharding, and pre-flight USD/token cost estimation (`batchin-batch` CLI), plus the `skills/batch-jsonl-validator/SKILL.md` Agent Skill.
- Expand `batchin-resilience` with `batchin_resilience.thinking` (`split_reasoning`, `ReasoningStreamParser` for split `<think>...</think>` streaming chunks) and `batchin_resilience.budget` (`SessionBudgetGuard`, `BudgetExceededError`, `estimate_tokens`), harden PII regex boundaries, and deterministically close losing hedged async iterators.
- Upgrade `@batchin/ai-sdk` (real Vercel prompt part translation, transformed SSE `ReadableStream` parts, `x-vaas-record-id` + `BATCHIN_API_BASE_URL` support), `@batchin/cli` (`node:util` `parseArgs`, clean `--json`, offline VaaS verify, and sanitize `doctor` logging to clear CodeQL `js/clear-text-logging`), `batchin` & `@batchin/sdk` (typed streaming errors, no-space `data:` SSE frames, EOF flush, AbortController timeout, LangChain `stream()`, remove duplicate healer/hedged modules), and `batchin-mcp-server` (scheme check, `batch_submit` required arg, URL-encoding, `protocolVersion` negotiation, Python `>=3.10`).
- Remove legacy `@batchin/contracts` package, sync documentation, SDK types, examples, and MCP catalog to the 9 active public catalog models, update RFC-0001 to reference `/v1/audit/pubkey/current`, and add runnable quickstarts, `docs/error-taxonomy.md`, `docs/integrations/coding-clients.md`, and `tests/test_gateway_conformance.py`.

## 1.3.0 (2026-12-28)

- Open-source `@batchin/json-auto-healer` (`packages/json-auto-healer`): zero-token deterministic LLM JSON / tool-call repair engine in TypeScript and Python with linear-time fence/quote scanning and 100 pathological benchmark fixtures (100/100 pass rate).
- Open-source `batchin-resilience` (`packages/resilience-python`): zero-dependency Python toolkit for RFC-0002 speculative hedged TTFT dual-dispatch streaming (`HedgedClient`, `race_hedged_streams`) and local Zero-Data-Retention PII & secret prompt guardrails (`PromptGuard`, `batchin-guard` CLI).
- Add offline RFC 8032 Ed25519 receipt and evidence bundle signing (`generate_keypair`, `sign_receipt`, `sign_evidence`, `sign_bundle`) to `packages/vaas-sdk-python`, completing RFC-0001 for self-hosted gateways.
- Add standard Agent Skills under `skills/` (`llm-json-healer`, `zdr-secret-guard`, `batchin-gateway`) installable via `npx skills add aw3703/batchin-public`.
- Resolve two CodeQL security findings in `@batchin/cli` and `@batchin/sdk` (eliminate API key prefix logging and linearize markdown fence stripping).

## 1.2.3 (2026-12-19)

- Add optional zero-dependency restricted Python/math scratchpad mode (`--with-python`, `--max-python-calls`, `--python-timeout`) to `benchmarks/altdata-sample/run_eval.py`: executes model code in an isolated `python3 -I` subprocess with empty temp cwd, stripped env, AST import/dunder validation, safe stdlib math allowlist, and output/timeout caps without consuming lab experiment budget.
- Refine `README.md`, `LEADERBOARD.md`, and `ANTI_CHEAT_SECURITY.md` with neutral technical tone, explicit known limitations (`n = 10` overlapping CIs, token-cost warning, pure-text vs `--with-python` caveat), and complete-run pilot reporting (moving partial `gpt-6.2-sol` timeout run to a footnote).

## 1.2.2 (2026-12-19)

- Populate `benchmarks/altdata-sample/LEADERBOARD.md` and `README.md` with verified live Dec 2026 frontier baselines (`kimi-k3.1-pro` 4/10, `gpt-6.2-sol` 2/10, `glm-5.4` 2/10, `deepseek-v4.1-flash` 1/10 with `0.763` CSTR dense reward) and `Transcript SHA-256` digests.
- Add SSE streaming (`stream=true` + `stream_options.include_usage`, opt-out via `--no-stream`), transient retry on HTTP 429/502/503/504, `--concurrency` live `as_completed` worker pool with deterministic ordered hashing, and `output_truncated` recovery (`truncated_turns` diagnostics) in `run_eval.py`.

## 1.2.1 (2026-12-19)

- Fix reasoning-model `<think>...</think>` JSON extraction in `benchmarks/altdata-sample/run_eval.py` so draft braces inside reasoning traces never cause false `invalid_json` penalties.
- Upgrade `altdata-eval` summary reporting with quantization & agent diagnostics (`dense_reward` mean, JSON validity %, out-of-bounds violation count, 390 K thermal runaway trips, prompt/completion tokens, latency, `--json-summary`, and multi-trial `--trials K` `pass@k` / `pass^k` / GRPO collapse metrics) while preserving deterministic `Transcript SHA-256` digests.
- Package `benchmarks/altdata-sample` with a zero-dependency `pyproject.toml` (`batchin-altdata-sample`) for 1-line `uvx` execution (`altdata-eval`) without cloning.
- Add `benchmarks/altdata-sample/adapters.py` exposing `OpenEnvAdapter` (`reset`/`step`/`state` + JSON wire handler), Prime Intellect `verifiers`-compatible `load_environment()`, and lazy UK AISI `Inspect AI` `altdata_inspect_task()`.
- Publish [`benchmarks/altdata-sample/ANTI_CHEAT_SECURITY.md`](benchmarks/altdata-sample/ANTI_CHEAT_SECURITY.md) detailing OOD enforcement and Berkeley-RDI-hardened Harbor dual-container verifier isolation, and elevate AltData RLVR benchmarks to the top of `README.md`.
- Fix release workflow asset glob (`dist/**/*.whl`, `dist/**/*.tar.gz`) and build `batchin-altdata-sample` distributions alongside SDK/MCP/VaaS packages.

## 1.2.0 (2026-12-19)

- Add `benchmarks/altdata-sample`: standalone, zero-dependency (Python stdlib) interactive physics & control RLVR evaluation runner (`cstr-kinetics-public`, `compositional-ode-public`) with independent public demo seeds (`1001–1005`), no-oracle reference solver (`10/10`), naive baseline (`0/10`), OpenAI & Anthropic adapters, Wilson 95% CI reporting, and deterministic `Transcript SHA-256` digests.
- Add `AltDataSampleRLVREnv`, smooth `dense_reward` partial credit, and `grpo_group_stats()` to `benchmarks/altdata-sample/envs.py` for Gymnasium / `verifiers`-style GRPO rollouts without zero-variance collapse.
- Add community [`benchmarks/altdata-sample/LEADERBOARD.md`](benchmarks/altdata-sample/LEADERBOARD.md), 1-click `.github/ISSUE_TEMPLATE/benchmark-result.yml` submission form, and academic [`CITATION.cff`](CITATION.cff) metadata.
- Upgrade `packages/mcp-server` with strict JSON Schema `inputSchema` and `outputSchema` across all 9 tools (Glama TDQS **A — 4.6/5**, Discovery Score **92%**).
- Harden CI, SBOM, and Release workflows (`run_eval.py --agent reference`, `contents: write` for SPDX SBOM attachment, removed retired `minimax-m3`, merged Dependabot updates).
- Align README USD PAYG table with live `/v1/models` pricing (`deepseek-v4-pro`, `deepseek-v4.1-flash`, `qwen3.8-max`, `qwen3.8-flash`) and standardize documentation to English-only.
- Add CLI `quote` and `trace` commands, explicit endpoint override, optional fallback gating, and truthful VaaS offline/RPC receipt verification.

## 1.0.0

- Publish the TypeScript and Python SDKs, CLI, MCP server, and VaaS verification clients.
- Add CI, CodeQL, SBOM, Dependabot, compliance, and release workflows.
