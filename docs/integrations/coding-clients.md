# Coding Client Integrations

Connect popular AI coding assistants directly to BatchIn (`https://api.batchin.tech`) with zero wrapper code. Check [`GET https://api.batchin.tech/v1/models`](https://api.batchin.tech/v1/models) for currently active public models (`kimi-k3.1-pro`, `kimi-k3.2-flash`, `glm-5.4`, `glm-5.3`, `deepseek-v4-pro`, `deepseek-v4.1-flash`, `qwen3.8-max`, `qwen3.8-flash`).

## Claude Code (Anthropic Messages API)

```bash
export ANTHROPIC_BASE_URL="https://api.batchin.tech"
export ANTHROPIC_API_KEY="bi_live_..."
export ANTHROPIC_MODEL="kimi-k3.1-pro"
claude
```

## Cline / Roo Code / OpenHands / Cursor (OpenAI API)

Configure an OpenAI-compatible provider:
- **Base URL**: `https://api.batchin.tech/v1`
- **API Key**: `bi_live_...`
- **Model ID**: `deepseek-v4-pro` or `deepseek-v4.1-flash` (or any model in `/v1/models`)

## Vercel AI SDK (`@batchin/ai-sdk`)

```ts
import { createBatchIn } from "@batchin/ai-sdk";

const batchin = createBatchIn({
  apiKey: process.env.BATCHIN_API_KEY,
  baseURL: process.env.BATCHIN_API_BASE_URL || "https://api.batchin.tech/v1",
});

const model = batchin("deepseek-v4.1-flash");
```

## Model Context Protocol (MCP)

Install from [`https://github.com/aw3703/batchin-public`](https://github.com/aw3703/batchin-public) and add to Claude Desktop or `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "batchin": {
      "command": "python3",
      "args": ["-m", "batchin_mcp.server"],
      "env": {
        "BATCHIN_API_KEY": "your-batchin-api-key"
      }
    }
  }
}
```
