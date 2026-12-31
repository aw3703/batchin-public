---
name: batch-jsonl-validator
description: >-
  Validate, shard, and pre-flight cost-estimate OpenAI/BatchIn Batch API JSONL
  workloads locally with zero dependencies before submitting asynchronous batch jobs.
---

# Local Batch JSONL Validator, Splitter & Cost Estimator

Use this skill before submitting any `.jsonl` file to an OpenAI-compatible Batch endpoint (`/v1/chat/completions` or `/v1/responses`) so malformed rows, duplicate `custom_id` keys, oversized shards, and unexpected token budgets are caught offline first.

## 1. Validate a JSONL Batch File

```bash
PYTHONPATH=packages/batch-tools-python/src python3 -m batchin_batch_tools.cli validate batch_input.jsonl --json
```

Checks performed locally with zero network calls:
- Valid JSON object per line
- Unique, non-empty `custom_id` (`<= 512` chars)
- `method == "POST"` and supported `url` (`/v1/chat/completions` or `/v1/responses`)
- Required `body.model` plus `body.messages` (chat) or `body.input` (responses)
- Cumulative byte size (`--max-bytes`) and request count (`--max-requests`) limits

## 2. Split Oversized Workloads into Compliant Shards

```bash
PYTHONPATH=packages/batch-tools-python/src python3 -m batchin_batch_tools.cli split batch_input.jsonl \
  --out-dir ./shards \
  --max-requests 5000 \
  --max-bytes 26214400
```

## 3. Pre-Flight Cost & Token Estimation

```bash
PYTHONPATH=packages/batch-tools-python/src python3 -m batchin_batch_tools.cli estimate batch_input.jsonl \
  --output-tokens-per-request 256 \
  --json
```

Notice that `estimate` uses offline reference rates for active BatchIn public text models unless custom rates are supplied, and explicitly flags unknown model IDs instead of guessing. Live rates and account entitlements are always read from `GET https://api.batchin.tech/v1/models`.
