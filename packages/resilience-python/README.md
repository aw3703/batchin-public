# batchin-resilience

Zero-dependency Python 3.10+ resilience toolkit for LLM gateways, coding agents, and inference clients — works with **any** OpenAI, Anthropic, Ollama, vLLM, or BatchIn endpoint with no API key required.

## Included Modules

1. **RFC-0002 Hedged TTFT Stream Racing (`batchin_resilience.hedged`)**: Dispatches a streaming request to your primary endpoint; if the first chunk does not arrive within the speculative TTFT threshold (default `1.2s`), launches a secondary hedged endpoint in parallel, pipes the winning stream, and immediately cancels the slower channel.
2. **Local ZDR Prompt Guard (`batchin_resilience.guard`)**: Scans and redacts secrets (`AKIA...`, `ghp_...`, `sk-...`, `Bearer ...`, JWTs, BatchIn keys) and PII (emails, SSNs, Luhn-validated credit cards, phone numbers) **locally before prompts leave your machine**.
3. **Reasoning Tag & Stream Splitter (`batchin_resilience.thinking`)**: Deterministically separates `<think>...</think>` blocks (including unclosed streaming chunks and split-boundary tags) from final answer text and merges API `reasoning_content`.
4. **Thread-Safe Session Budget Guard (`batchin_resilience.budget`)**: Enforces local `max_usd`, `max_tokens`, and `max_requests` limits across concurrent agent loops with `check_affordability()` pre-flight checks.
5. **Offline CLI (`batchin-guard`)**: Scan or redact local prompt/log files in CI or coding-agent hooks with zero network calls.

## Quickstart

### 1. Local Secret & PII Guardrail

```python
from batchin_resilience import sanitize_prompt_payload, scan_secrets

payload = {
    "model": "deepseek-v4.1-flash",
    "messages": [
        {"role": "user", "content": "Email jane@example.com with key ghp_1234567890abcdefghij123456"}
    ],
}

findings = scan_secrets(payload)
clean = sanitize_prompt_payload(payload, redact_pii_enabled=True, redact_secrets_enabled=True)
```

### 2. Hedged Dual-Dispatch TTFT Racing

```python
import asyncio
from batchin_resilience import HedgedClient

client = HedgedClient(speculative_timeout_seconds=1.0)
result = await client.execute_stream(primary_factory, secondary_factory)
print(result.winner, result.ttft_ms, result.cancelled_loser)
```

### 3. CLI Scan (Zero Dependencies)

```bash
python3 -m batchin_resilience.cli scan prompt.json
python3 -m batchin_resilience.cli redact prompt.json --pii --secrets
```

### 4. Streaming Reasoning Splitter & Session Budget Caps

```python
from batchin_resilience import ReasoningStreamParser, SessionBudgetGuard, BudgetExceededError

parser = ReasoningStreamParser()
parser.feed("<thi")
parser.feed("nk>Step 1</thi")
parser.feed("nk>Final answer")
parser.flush()
print(parser.result.reasoning, "->", parser.result.answer)

guard = SessionBudgetGuard(max_usd=1.00, max_tokens=200_000, max_requests=50)
guard.check_affordability(estimated_usd=0.05, estimated_tokens=4000)
guard.record_usage(cost_usd=0.04, prompt_tokens=2500, completion_tokens=800)
```
