"""Offline CLI for scanning and redacting PII & secrets from prompt/JSON files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .guard import sanitize_prompt_payload, scan_secrets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="batchin-guard",
        description="Local zero-dependency secret & PII scanner/redactor for LLM prompts.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan_p = sub.add_parser("scan", help="Scan a text or JSON file for leaked secrets.")
    scan_p.add_argument("path", help="File path or '-' for stdin")

    redact_p = sub.add_parser("redact", help="Redact PII and/or secrets from a text or JSON file.")
    redact_p.add_argument("path", help="File path or '-' for stdin")
    redact_p.add_argument("--pii", action="store_true", help="Redact PII (emails, SSN, Luhn cards, phones)")
    redact_p.add_argument("--secrets", action="store_true", help="Redact API keys, Bearer tokens, JWTs")

    args = parser.parse_args(argv)
    raw = sys.stdin.read() if args.path == "-" else Path(args.path).read_text(encoding="utf-8")

    try:
        parsed = json.loads(raw)
        is_json = True
    except json.JSONDecodeError:
        parsed = raw
        is_json = False

    if args.command == "scan":
        findings = scan_secrets(parsed)
        print(
            json.dumps(
                {
                    "ok": len(findings) == 0,
                    "count": len(findings),
                    "findings": [{"kind": f.kind, "path": f.path, "preview": f.preview} for f in findings],
                },
                indent=2,
            )
        )
        return 0 if not findings else 1

    do_pii = args.pii or (not args.pii and not args.secrets)
    do_secrets = args.secrets or (not args.pii and not args.secrets)
    cleaned = sanitize_prompt_payload(parsed, redact_pii_enabled=do_pii, redact_secrets_enabled=do_secrets)
    if is_json:
        print(json.dumps(cleaned, indent=2, ensure_ascii=False))
    else:
        print(cleaned)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
