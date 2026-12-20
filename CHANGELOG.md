# Changelog

All notable changes to the public BatchIn developer resources are documented here.

## 1.2.0 (2026-12-19)

- Add `benchmarks/altdata-sample`: standalone, zero-dependency (Python stdlib) interactive physics & control RLVR evaluation runner (`cstr-kinetics-public`, `compositional-ode-public`) with independent public demo seeds (`1001–1005`), no-oracle reference solver (`10/10`), naive baseline (`0/10`), OpenAI & Anthropic adapters, Wilson 95% CI reporting, and deterministic `Transcript SHA-256` digests.
- Add `AltDataSampleRLVREnv`, smooth `dense_reward` partial credit, and `grpo_group_stats()` to `benchmarks/altdata-sample/envs.py` for Gymnasium / `verifiers`-style GRPO rollouts without zero-variance collapse.
- Add community [`benchmarks/altdata-sample/LEADERBOARD.md`](benchmarks/altdata-sample/LEADERBOARD.md), 1-click `.github/ISSUE_TEMPLATE/benchmark-result.yml` submission form, and academic [`CITATION.cff`](CITATION.cff) metadata.
- Upgrade `packages/mcp-server` with strict JSON Schema `inputSchema` and `outputSchema` across all 9 tools (Glama TDQS **A — 4.6/5**, Discovery Score **92%**).
- Harden CI, SBOM, and Release workflows (`run_eval.py --agent reference`, `contents: write` for SPDX SBOM attachment, removed retired `minimax-m3`, merged Dependabot updates).
- Align README USD PAYG table with live `/v1/models` pricing (`deepseek-v4-pro`, `deepseek-v4.1-flash`, `qwen3.8-max`, `qwen3.8-flash`) and standardize documentation to English-only.
- Add CLI `quote` and `trace` commands, explicit endpoint override, optional fallback gating, and truthful VaaS offline/RPC receipt verification.

## 1.0.0

- Publish the TypeScript and Python SDKs, CLI, MCP server, VaaS verification clients, and public contracts.
- Add CI, CodeQL, SBOM, Dependabot, compliance, and release workflows.
