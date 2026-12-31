# batchin-batch-tools

Zero-dependency Python 3.10+ toolkit to **validate**, **build**, **split**, and **pre-flight cost-estimate** OpenAI-compatible Batch API `.jsonl` files completely offline before uploading or calling `POST /v1/batches`.

## Features

1. **Structural JSONL Validation (`validate_jsonl`)**: Verifies JSON objects per line, unique non-empty `custom_id` (`<= 512` chars), `method == "POST"`, supported endpoints (`/v1/chat/completions`, `/v1/responses`), valid `body.model`, `body.messages` / `body.input`, positive integer token limits, and max file byte / request count budgets.
2. **Deterministic Sharding (`split_jsonl`)**: Splits oversized batch workloads into valid JSONL shards honoring both `--max-requests` and `--max-bytes`.
3. **JSONL Builder (`build_jsonl`)**: Builds and validates Batch JSONL from request tuples or bare request payloads.
4. **Pre-Flight Token & USD Estimation (`estimate_batch_cost`)**: Estimates input/output tokens and reference USD cost per model (flagging unknown models explicitly instead of silently guessing).

## Quickstart

```python
from batchin_batch_tools import build_jsonl, estimate_batch_cost, split_jsonl, validate_jsonl

jsonl_text = build_jsonl([
    {"model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": "Summarize SEC 10-K risk factors."}]},
    {"model": "glm-5.3", "messages": [{"role": "user", "content": "Extract segment revenue table as JSON."}]},
])

report = validate_jsonl(jsonl_text)
assert report.ok

shards = split_jsonl(jsonl_text, max_requests=1)
estimate = estimate_batch_cost(jsonl_text, estimated_output_tokens_per_request=256)
print(estimate.total_cost_usd, estimate.unknown_models)
```

### Offline CLI (`batchin-batch`)

```bash
batchin-batch validate batch.jsonl --json
batchin-batch split batch.jsonl --out-dir ./shards --max-requests 5000 --max-bytes 26214400
batchin-batch estimate batch.jsonl --output-tokens-per-request 256 --json
```
