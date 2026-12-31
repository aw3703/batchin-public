"""Offline CLI for validating, splitting, and estimating Batch API JSONL workloads."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .validator import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_REQUESTS,
    estimate_batch_cost,
    split_jsonl,
    validate_jsonl,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="batchin-batch",
        description="Zero-dependency validator, splitter, and cost estimator for Batch API JSONL files.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    val_p = sub.add_parser("validate", help="Validate a Batch JSONL file offline.")
    val_p.add_argument("path", help="Path to input .jsonl file")
    val_p.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    val_p.add_argument("--max-requests", type=int, default=DEFAULT_MAX_REQUESTS)
    val_p.add_argument("--json", action="store_true", help="Emit structured JSON output")

    split_p = sub.add_parser("split", help="Split a Batch JSONL file into size/count-bounded shards.")
    split_p.add_argument("path", help="Path to input .jsonl file")
    split_p.add_argument("--out-dir", required=True, help="Output directory for shard files")
    split_p.add_argument("--max-requests", type=int, default=10_000)
    split_p.add_argument("--max-bytes", type=int, default=25 * 1024 * 1024)

    est_p = sub.add_parser("estimate", help="Estimate tokens and reference USD cost for a Batch JSONL file.")
    est_p.add_argument("path", help="Path to input .jsonl file")
    est_p.add_argument("--model", default=None, help="Override model ID for cost estimation")
    est_p.add_argument("--output-tokens-per-request", type=int, default=256)
    est_p.add_argument("--discount-rate", type=float, default=0.0)
    est_p.add_argument("--json", action="store_true", help="Emit structured JSON output")

    args = parser.parse_args(argv)
    input_path = Path(args.path)

    if args.command == "validate":
        report = validate_jsonl(input_path, max_bytes=args.max_bytes, max_requests=args.max_requests)
        payload = {
            "ok": report.ok,
            "total_lines": report.total_lines,
            "valid_lines": report.valid_lines,
            "byte_size": report.byte_size,
            "models": report.models,
            "estimated_input_tokens": report.estimated_input_tokens,
            "errors": [asdict(e) for e in report.errors],
        }
        print(json.dumps(payload, indent=2))
        return 0 if report.ok else 1

    if args.command == "split":
        shards = split_jsonl(input_path, max_requests=args.max_requests, max_bytes=args.max_bytes)
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written: list[str] = []
        stem = input_path.stem
        for idx, shard_text in enumerate(shards, start=1):
            shard_path = out_dir / f"{stem}.part-{idx:04d}.jsonl"
            shard_path.write_text(shard_text + "\n", encoding="utf-8")
            written.append(str(shard_path))
        print(json.dumps({"shards": len(written), "files": written}, indent=2))
        return 0

    est = estimate_batch_cost(
        input_path,
        model_override=args.model,
        estimated_output_tokens_per_request=args.output_tokens_per_request,
        discount_rate=args.discount_rate,
    )
    payload = {
        "valid": est.valid,
        "request_count": est.request_count,
        "estimated_input_tokens": est.estimated_input_tokens,
        "estimated_output_tokens": est.estimated_output_tokens,
        "input_cost_usd": est.input_cost_usd,
        "output_cost_usd": est.output_cost_usd,
        "total_cost_usd": est.total_cost_usd,
        "discount_rate": est.discount_rate,
        "all_models_priced": est.all_models_priced,
        "unknown_models": list(est.unknown_models),
        "by_model": est.by_model,
        "errors": [asdict(e) for e in est.errors],
    }
    print(json.dumps(payload, indent=2))
    return 0 if est.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
