<div align="center">

```
 ____        _       _     ___
| __ )  __ _| |_ ___| |__ |_ _|_ __
|  _ \ / _` | __/ __| '_ \ | || '_ \
| |_) | (_| | || (__| | | || || | | |
|____/ \__,_|\__\___|_| |_|___|_| |_|
```

# BatchIn

### 聚焦国产前沿模型的可验证推理网关 · OpenAI & Anthropic 双协议兼容 · VaaS 密码学存证

[![CI](https://img.shields.io/github/actions/workflow/status/aw3703/batchin-public/ci.yml?branch=main&label=CI%20Monorepo%20Gate&style=for-the-badge)](https://github.com/aw3703/batchin-public/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=for-the-badge)](LICENSE)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-6BA539?style=for-the-badge&logo=openapiinitiative&logoColor=white)](https://api.batchin.tech/openapi.json)

[**云端控制台**](https://batchin.tech) · [**国产前沿模型目录**](https://batchin.tech/zh/models) · [**AltData 物理评测（Preview）**](https://batchin.tech/zh/benchmarks) · [**VaaS 收据验真**](https://batchin.tech/zh/verify) · [**English README**](README.md)

</div>

---

## 为什么选择 BatchIn？

自主编程与多步 Agent 框架（**Claude Code**、**Cline**、**Roo Code**、**Cursor**、**OpenHands**）在长上下文和多轮工具调用中消耗极高。**BatchIn** 提供面向 **国产前沿模型** 的统一美元计费推理网关，原生同时兼容 **OpenAI（`/v1/chat/completions`、`/v1/responses`）** 与 **Anthropic（`/v1/messages`）** 协议：

- **主推国产前沿模型（兼顾海外兼容路由）**：一站式提供 **Kimi K3.1 Pro**、**MiniMax-M4**、**GLM-5.4**、**DeepSeek-V4-Pro**、**DeepSeek-V4.1-Flash**、**Qwen3.8-Max** 与 **Kling-v3**，并保留海外模型二级兼容路由，保障既有调用零中断。
- **开箱接入 Claude Code / Cursor / Cline**：仅需修改 `ANTHROPIC_BASE_URL` 或 `OPENAI_BASE_URL` 指向 `api.batchin.tech`，无需改写业务代码。
- **VaaS 可验证执行存证**：每次计费调用均生成基于 **RFC 8032 Ed25519** 的密码学签名收据，可在 [`batchin.tech/zh/verify`](https://batchin.tech/zh/verify) 或通过开源 `vaas-sdk` 离线校验。
- **BatchIn-AltData 物理世界基准评测（`v0.2-dev Preview`）**：面向具身物理与工业双控的第一性原理评测集，用抗背题盲测验证模型真实推理能力与未降级执行质量。

---

## 主推国产前沿模型矩阵

| 模型 ID | 厂商 | 上下文 | 兼容协议 | BatchIn PAYG（美元 / 1M 输入 / 输出） | 核心场景 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `kimi-k3.1-pro` | 月之暗面 | 1M | OpenAI + Anthropic | `$0.98 / $4.90` | 长程 Agent 编程与 3D 推理 |
| `minimax-m4` | MiniMax | 1M | OpenAI + Anthropic | `$0.48 / $1.86` | 2.74T MoE 原生多模态编排 |
| `glm-5.4` | 智谱 / Z.ai | 1M | OpenAI + Anthropic | `$0.84 / $2.64` | Loop Transformer · 128K 输出全栈开发 |
| `deepseek-v4-pro` | DeepSeek | 1M | OpenAI + Anthropic | `$0.28 / $0.56` | SWE-bench 深度推理与工具调用 |
| `deepseek-v4.1-flash` | DeepSeek | 1M | OpenAI + Anthropic | `$0.10 / $0.40` | 高速低成本执行节点与自动化测试 |
| `qwen3.8-max` | 通义千问 | 256K | OpenAI + Anthropic | `$1.25 / $3.75` | 通用推理与多语言代码 |

> 实时模型列表：[`https://api.batchin.tech/v1/models`](https://api.batchin.tech/v1/models)

---

## 30 秒接入（Claude Code / Agent 工具）

```bash
export ANTHROPIC_BASE_URL="https://api.batchin.tech"
export ANTHROPIC_API_KEY="bi_live_..."
export ANTHROPIC_MODEL="kimi-k3.1-pro"
```

更多配置模板见 [`examples/agent-configs/claude-code.sh`](examples/agent-configs/claude-code.sh) 及 [`examples/agent-configs/`](examples/agent-configs/)。

---

## BatchIn-AltData 物理世界基准评测（`v0.2-dev Preview`）

> **当前状态**：早期开发预览版（Preview），完整版开源评测框架与远端盲测提交通道正在持续开发中。

- **7 大程序化第一性原理实验**：3D/2D 遮挡刚体视觉、576 世界 SHA-256 结构 OOD 组合 ODE、催化 CSTR 反应釜双控、非规范鞘层力学、黑箱反应釜与流体热网控制。
- **已验证审计边界**：`107/107 (100%)` 无先验可解 · `0/106 (0%)` 朴素基线 · `L2 区分层 20.0% (3/15)` · `L3 探索层 0.0% (0/27)` · Harbor 双容器权限隔离。
- **在线预览与接口**：[`https://batchin.tech/zh/benchmarks`](https://batchin.tech/zh/benchmarks) · [`GET https://api.batchin.tech/v1/benchmarks/altdata`](https://api.batchin.tech/v1/benchmarks/altdata)

## 开源协议

Apache-2.0，详见 [LICENSE](LICENSE)。
