#!/usr/bin/env bash
# Drop-in BatchIn Open-Source Frontier Model setup for Claude Code, Cline, Roo Code, OpenHands & OpenAI SDKs.
# Get your API key at https://batchin.tech

# 1) Anthropic Messages API (/v1/messages) — works directly with Claude Code
export ANTHROPIC_BASE_URL="https://api.batchin.tech"
export ANTHROPIC_API_KEY="${BATCHIN_API_KEY:?Set BATCHIN_API_KEY first}"
export ANTHROPIC_MODEL="${ANTHROPIC_MODEL:-kimi-k3.1-pro}"

# 2) OpenAI Chat Completions & Responses API (/v1) — works with Cline, Roo Code, Cursor, OpenHands
export OPENAI_BASE_URL="https://api.batchin.tech/v1"
export OPENAI_API_KEY="${BATCHIN_API_KEY}"

echo "BatchIn configured: ANTHROPIC_MODEL=${ANTHROPIC_MODEL}"
echo "Public models: kimi-k3.1-pro | kimi-k3.2-flash | glm-5.4 | glm-5.3 | glm-5.3-flash | deepseek-v4-pro | deepseek-v4.1-flash | qwen3.8-max | qwen3.8-flash"
