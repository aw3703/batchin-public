"""Zero-dependency toolkit for validating, building, splitting, and estimating Batch API JSONL."""

from .validator import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_REQUESTS,
    DEFAULT_REFERENCE_RATES,
    SUPPORTED_BATCH_URLS,
    BatchCostEstimate,
    BatchValidationError,
    BatchValidationReport,
    build_jsonl,
    estimate_batch_cost,
    split_jsonl,
    validate_jsonl,
)

__all__ = [
    "DEFAULT_MAX_BYTES",
    "DEFAULT_MAX_REQUESTS",
    "DEFAULT_REFERENCE_RATES",
    "SUPPORTED_BATCH_URLS",
    "BatchCostEstimate",
    "BatchValidationError",
    "BatchValidationReport",
    "build_jsonl",
    "estimate_batch_cost",
    "split_jsonl",
    "validate_jsonl",
]
