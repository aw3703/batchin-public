# Changelog

All notable changes to the public BatchIn developer resources are documented here.

## Unreleased

- Add `benchmarks/altdata-sample`: standalone, zero-dependency (Python stdlib) interactive physics & control evaluation runner (`cstr-kinetics-public`, `compositional-ode-public`) with independent public demo seeds (`1001–1005`), no-oracle reference solver (`10/10`), naive baseline (`0/10`), OpenAI & Anthropic adapters, Wilson 95% CI reporting, and SHA-256 transcript digests.
- Align README USD PAYG table with live `/v1/models` pricing (`deepseek-v4-pro`, `deepseek-v4.1-flash`, `qwen3.8-max`, `qwen3.8-flash`).
- Reframe BatchIn documentation and agent configs around open-source frontier models (Kimi K3.1 Pro, MiniMax-M4, GLM-5.4, DeepSeek-V4, Qwen3.8) with closed-weight compatibility routing.
- Add BatchIn-AltData physical-world benchmark preview (`v0.2-dev`) links and API reference.
- Standardize repository documentation to English-only (removed `README_CN.md`).
- Make SDK, CLI, MCP, and VaaS examples reflect live catalog and evidence requirements.
- Add CLI `quote` and `trace` commands and an explicit endpoint override.
- Gate optional model fallback and keep unsupported models out of MCP discovery.
- Keep VaaS verification truthful when a chain RPC cannot verify a receipt.

## 1.0.0

- Publish the TypeScript and Python SDKs, CLI, MCP server, VaaS verification clients, and public contracts.
- Add CI, CodeQL, SBOM, Dependabot, compliance, and release workflows.
