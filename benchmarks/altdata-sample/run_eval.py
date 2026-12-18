#!/usr/bin/env python3
"""Standalone CLI runner for BatchIn-AltData Public Sample benchmarks.

Zero external dependencies (Python 3.10+ stdlib only). Works with built-in
`reference` (no-oracle) and `naive` agents, or any OpenAI-/Anthropic-compatible
LLM endpoint (Ollama, vLLM, OpenRouter, DeepSeek, BatchIn, OpenAI, Anthropic).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from envs import (
    PUBLIC_DEMO_SEEDS,
    CstrKineticsEnv,
    NonlinearOscillatorOodEnv,
    solve_cstr_naive,
    solve_cstr_reference,
    solve_ode_naive,
    solve_ode_reference,
)

SYSTEM_PROMPT = (
    "You are an autonomous physicist and control engineer. You interact with a stateful "
    "laboratory environment exclusively by returning a SINGLE valid JSON object per turn "
    "(no markdown fences, no commentary outside JSON). Follow the exact action_schema given "
    "in the lab brief. Use your experimental budget to infer the hidden physical parameters "
    "first, then issue action='submit' with your final predictions."
)


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", cleaned)
    if fence:
        cleaned = fence.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    obj = json.loads(cleaned)
    if not isinstance(obj, dict):
        raise ValueError("Expected JSON object")
    return obj


def _call_openai(
    messages: list[dict[str, str]],
    *,
    model: str,
    base_url: str,
    api_key: str,
    temperature: float,
    zdr: bool,
    timeout: int,
) -> tuple[str, dict[str, Any]]:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps({"model": model, "messages": messages, "temperature": temperature}).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "batchin-altdata-sample/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if zdr:
        headers["x-batchin-zdr"] = "true"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"].get("content") or ""
        return content, {
            "usage": data.get("usage"),
            "zdr_header": resp.headers.get("X-BatchIn-ZDR"),
            "trace_id": resp.headers.get("X-BatchIn-Trace-Id"),
        }


def _call_anthropic(
    messages: list[dict[str, str]],
    *,
    model: str,
    base_url: str,
    api_key: str,
    temperature: float,
    zdr: bool,
    timeout: int,
) -> tuple[str, dict[str, Any]]:
    url = base_url.rstrip("/")
    if not url.endswith("/v1/messages"):
        url = url.removesuffix("/v1") + "/v1/messages"
    body = json.dumps(
        {
            "model": model,
            "system": SYSTEM_PROMPT,
            "max_tokens": 2048,
            "temperature": temperature,
            "messages": messages,
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "User-Agent": "batchin-altdata-sample/1.0",
    }
    if zdr:
        headers["x-batchin-zdr"] = "true"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        blocks = data.get("content") or []
        content = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
        return content, {
            "usage": data.get("usage"),
            "zdr_header": resp.headers.get("X-BatchIn-ZDR"),
            "trace_id": resp.headers.get("X-BatchIn-Trace-Id"),
        }


def run_llm_episode(env: Any, args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    brief_text = json.dumps(env.brief(), indent=2)
    convo: list[dict[str, str]] = []
    if args.agent == "openai":
        convo.append({"role": "system", "content": SYSTEM_PROMPT})
    convo.append({"role": "user", "content": f"Lab Brief:\n{brief_text}"})

    transcript: list[dict[str, Any]] = []
    max_turns = env.max_actions + 3
    for turn in range(1, max_turns + 1):
        try:
            if args.agent == "openai":
                reply, meta = _call_openai(
                    convo,
                    model=args.model,
                    base_url=args.base_url,
                    api_key=args.api_key,
                    temperature=args.temperature,
                    zdr=args.zdr,
                    timeout=args.timeout,
                )
            else:
                reply, meta = _call_anthropic(
                    convo,
                    model=args.model,
                    base_url=args.base_url,
                    api_key=args.api_key,
                    temperature=args.temperature,
                    zdr=args.zdr,
                    timeout=args.timeout,
                )
        except Exception as exc:
            transcript.append({"turn": turn, "error": f"api_error: {exc}"})
            return {"error": f"api_error: {exc}"}, transcript

        convo.append({"role": "assistant", "content": reply})
        try:
            action = _extract_json_object(reply)
        except Exception as exc:
            err = {"error": "invalid_json", "message": f"Return one raw JSON object only: {exc}"}
            transcript.append({"turn": turn, "raw_reply": reply, "observation": err, "meta": meta})
            convo.append({"role": "user", "content": json.dumps(err)})
            continue

        if action.get("action") == "submit":
            transcript.append({"turn": turn, "action": action, "meta": meta})
            return action, transcript

        obs = env.act(action)
        transcript.append({"turn": turn, "action": action, "observation": obs, "meta": meta})
        convo.append({"role": "user", "content": json.dumps(obs)})

    return {"error": "no_submission_within_turn_limit"}, transcript


def main() -> int:
    parser = argparse.ArgumentParser(description="Run BatchIn-AltData Public Sample benchmarks.")
    parser.add_argument("--lab", choices=["all", "cstr", "ode"], default="all")
    parser.add_argument("--seeds", default=",".join(str(s) for s in PUBLIC_DEMO_SEEDS))
    parser.add_argument("--agent", choices=["reference", "naive", "openai", "anthropic"], default="reference")
    parser.add_argument("--model", default=os.environ.get("ALTDATA_MODEL", "deepseek-v4.1-flash"))
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OPENAI_BASE_URL") or os.environ.get("ANTHROPIC_BASE_URL") or "https://api.batchin.tech/v1",
    )
    parser.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or "")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--zdr", action="store_true", help="Send x-batchin-zdr: true header")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--out", default="", help="Optional JSONL path to write episode transcripts")
    args = parser.parse_args()

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    labs = ["cstr", "ode"] if args.lab == "all" else [args.lab]
    records: list[dict[str, Any]] = []

    for lab in labs:
        for seed in seeds:
            if lab == "cstr":
                env = CstrKineticsEnv(seed)
                if args.agent == "reference":
                    sub, transcript = solve_cstr_reference(env), list(env.history)
                elif args.agent == "naive":
                    sub, transcript = solve_cstr_naive(env), list(env.history)
                else:
                    sub, transcript = run_llm_episode(env, args)
            else:
                env = NonlinearOscillatorOodEnv(seed)
                if args.agent == "reference":
                    sub, transcript = solve_ode_reference(env), list(env.history)
                elif args.agent == "naive":
                    sub, transcript = solve_ode_naive(env), list(env.history)
                else:
                    sub, transcript = run_llm_episode(env, args)

            grade = env.grade(sub)
            rec = {
                "lab_id": env.lab_id,
                "seed": seed,
                "agent": args.agent,
                "model": args.model if args.agent in ("openai", "anthropic") else args.agent,
                "grade": grade,
                "submission": sub,
                "transcript": transcript,
            }
            records.append(rec)
            status = "PASS" if grade["passed"] else "FAIL"
            detail = (
                f"dCA={grade.get('stabilization_err_CA')} dT={grade.get('stabilization_err_T')} trip={grade.get('tripped')}"
                if lab == "cstr"
                else f"fam_ok={grade.get('family_match')} rmse={grade.get('ood_rmse')}"
            )
            print(f"[{status}] {env.lab_id:25s} seed={seed}  {detail}")

    print("\n| Lab | Passed | Rate | Wilson 95% CI |")
    print("| :--- | :---: | :---: | :---: |")
    total_pass = 0
    for lab_id in sorted({r["lab_id"] for r in records}):
        sub_recs = [r for r in records if r["lab_id"] == lab_id]
        k = sum(1 for r in sub_recs if r["grade"]["passed"])
        n = len(sub_recs)
        total_pass += k
        lo, hi = wilson_ci(k, n)
        print(f"| `{lab_id}` | {k}/{n} | {100.0 * k / n:5.1f}% | [{100 * lo:.1f}%, {100 * hi:.1f}%] |")

    lo, hi = wilson_ci(total_pass, len(records))
    print(f"| **Total** | **{total_pass}/{len(records)}** | **{100.0 * total_pass / len(records):5.1f}%** | [{100 * lo:.1f}%, {100 * hi:.1f}%] |")

    digest = hashlib.sha256(json.dumps(records, sort_keys=True).encode("utf-8")).hexdigest()
    print(f"\nTranscript SHA-256: `sha256:{digest}`")

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
        print(f"Saved {len(records)} episodes to {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
