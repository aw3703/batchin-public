#!/usr/bin/env python3
"""Standalone CLI runner for BatchIn-AltData Public Sample benchmarks.

Zero external dependencies (Python 3.10+ stdlib only). Works with built-in
`reference` (no-oracle) and `naive` agents, or any OpenAI-/Anthropic-compatible
LLM endpoint (Ollama, vLLM, OpenRouter, DeepSeek, BatchIn, OpenAI, Anthropic).

Outputs binary pass rates with Wilson 95% CIs, continuous GRPO `dense_reward`,
quantization/tool-call diagnostics (JSON validity, out-of-bounds violations,
390 K runaway trips, token & latency Pareto metrics), multi-trial `pass@k` /
`pass^k` reliability (`--trials K`), and a deterministic `Transcript SHA-256`.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

try:
    from .envs import (
        PUBLIC_DEMO_SEEDS,
        CstrKineticsEnv,
        NonlinearOscillatorOodEnv,
        grpo_group_stats,
        solve_cstr_naive,
        solve_cstr_reference,
        solve_ode_naive,
        solve_ode_reference,
    )
except ImportError:
    from envs import (
        PUBLIC_DEMO_SEEDS,
        CstrKineticsEnv,
        NonlinearOscillatorOodEnv,
        grpo_group_stats,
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

PYTHON_TOOL_PROMPT_SUFFIX = (
    "\n\nOptional local math/Python scratchpad enabled (stdlib math/statistics/json/random/"
    "itertools/functools/collections/decimal/fractions only; no filesystem or network access; "
    "up to {max_calls} calls per episode; does NOT consume your lab action budget). "
    'To run a calculation or parameter fit, emit: {{"action": "python", "code": "import math\\nprint(1+1)"}}. '
    "Use print() to see results."
)

_MAX_PYTHON_CODE_CHARS = 32768
_MAX_PYTHON_OUTPUT_CHARS = 4096

_PYTHON_SANDBOX_DRIVER = r"""
import ast
import io
import json
import sys
from contextlib import redirect_stdout, redirect_stderr

try:
    import resource
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
except Exception:
    pass

ALLOWED_MODULES = {
    "math",
    "cmath",
    "statistics",
    "fractions",
    "decimal",
    "itertools",
    "functools",
    "collections",
    "json",
    "random",
    "bisect",
    "heapq",
    "operator",
}

def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0:
        raise ImportError("Relative imports are not allowed")
    root = str(name).split(".")[0]
    if root not in ALLOWED_MODULES:
        raise ImportError(f"Module '{name}' is not allowed in the math sandbox")
    return __import__(name, globals, locals, fromlist, 0)

SAFE_BUILTINS = {
    "__import__": _safe_import,
    "abs": abs,
    "all": all,
    "any": any,
    "bin": bin,
    "bool": bool,
    "callable": callable,
    "chr": chr,
    "complex": complex,
    "dict": dict,
    "divmod": divmod,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "format": format,
    "frozenset": frozenset,
    "hex": hex,
    "int": int,
    "isinstance": isinstance,
    "issubclass": issubclass,
    "iter": iter,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "next": next,
    "oct": oct,
    "ord": ord,
    "pow": pow,
    "print": print,
    "range": range,
    "repr": repr,
    "reversed": reversed,
    "round": round,
    "set": set,
    "slice": slice,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "type": type,
    "zip": zip,
    "Exception": Exception,
    "ValueError": ValueError,
    "TypeError": TypeError,
    "ZeroDivisionError": ZeroDivisionError,
    "KeyError": KeyError,
    "IndexError": IndexError,
    "RuntimeError": RuntimeError,
}

def _validate_ast(source: str) -> None:
    tree = ast.parse(source, mode="exec")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_MODULES:
                    raise ImportError(f"Import '{alias.name}' is not allowed")
        elif isinstance(node, ast.ImportFrom):
            if node.level != 0 or not node.module:
                raise ImportError("Relative imports are not allowed")
            root = node.module.split(".")[0]
            if root not in ALLOWED_MODULES:
                raise ImportError(f"Import from '{node.module}' is not allowed")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                raise ValueError(f"Access to dunder attribute '{node.attr}' is not allowed")
        elif isinstance(node, ast.Name):
            if node.id.startswith("__"):
                raise ValueError(f"Access to dunder name '{node.id}' is not allowed")

source = sys.stdin.read()
out_buf = io.StringIO()
err_buf = io.StringIO()
ok = True
error_msg = ""

try:
    _validate_ast(source)
    compiled = compile(source, "<altdata-python>", "exec")
    ns = {"__builtins__": SAFE_BUILTINS}
    with redirect_stdout(out_buf), redirect_stderr(err_buf):
        exec(compiled, ns, ns)
except Exception as exc:
    ok = False
    error_msg = f"{type(exc).__name__}: {exc}"

sys.stdout.write(json.dumps({
    "ok": ok,
    "stdout": out_buf.getvalue(),
    "stderr": err_buf.getvalue(),
    "error": error_msg,
}))
"""


def _truncate_text(text: str, limit: int = _MAX_PYTHON_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} chars]"


def run_restricted_python(code: str, *, timeout: float = 5.0) -> dict[str, Any]:
    """Run model-provided math/fitting code in an isolated stdlib-only subprocess.

    Best-effort local sandbox (isolated `python3 -I`, empty temp working dir,
    stripped env vars, AST dunder/import blocklist, restricted builtins, and wall
    timeout). Not a kernel/VM isolation boundary.
    """
    if not isinstance(code, str) or not code.strip():
        return {"ok": False, "stdout": "", "stderr": "", "error": "code must be a non-empty string"}
    if len(code) > _MAX_PYTHON_CODE_CHARS:
        return {
            "ok": False,
            "stdout": "",
            "stderr": "",
            "error": f"code exceeds {_MAX_PYTHON_CODE_CHARS} character limit",
        }

    with tempfile.TemporaryDirectory(prefix="altdata-py-") as tmpdir:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", _PYTHON_SANDBOX_DRIVER],
                input=code,
                capture_output=True,
                text=True,
                cwd=tmpdir,
                env={"PATH": "", "PYTHONIOENCODING": "utf-8"},
                timeout=max(0.2, float(timeout)),
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "stdout": "",
                "stderr": "",
                "error": f"timeout: exceeded {timeout:.1f}s execution limit",
            }
        except Exception as exc:
            return {"ok": False, "stdout": "", "stderr": "", "error": f"sandbox_error: {exc}"}

    raw_out = (proc.stdout or "").strip()
    if not raw_out:
        return {
            "ok": False,
            "stdout": "",
            "stderr": _truncate_text(proc.stderr or ""),
            "error": f"process exited with code {proc.returncode}",
        }
    try:
        parsed = json.loads(raw_out)
    except json.JSONDecodeError:
        return {
            "ok": False,
            "stdout": _truncate_text(raw_out),
            "stderr": _truncate_text(proc.stderr or ""),
            "error": f"sandbox_output_parse_error (exit {proc.returncode})",
        }

    return {
        "ok": bool(parsed.get("ok")),
        "stdout": _truncate_text(str(parsed.get("stdout", ""))),
        "stderr": _truncate_text(str(parsed.get("stderr", ""))),
        "error": _truncate_text(str(parsed.get("error", ""))) if parsed.get("error") else "",
    }

_THINK_BLOCK_RE = re.compile(
    r"<(?:think|thought|reasoning)\b[^>]*>[\s\S]*?</(?:think|thought|reasoning)>",
    re.IGNORECASE,
)
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def _scan_json_dicts(text: str) -> list[dict[str, Any]]:
    decoder = json.JSONDecoder()
    objs: list[dict[str, Any]] = []
    idx = 0
    n = len(text)
    while idx < n:
        pos = text.find("{", idx)
        if pos == -1:
            break
        try:
            parsed, end = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            idx = pos + 1
            continue
        if isinstance(parsed, dict):
            objs.append(parsed)
        idx = max(pos + 1, end)
    return objs


def _extract_json_object(text: str) -> dict[str, Any]:
    """Extract the final JSON action object, safely ignoring <think>...</think> traces."""
    stripped = _THINK_BLOCK_RE.sub("", text).strip()
    # Handle truncated unclosed closing tag if a model emitted `...</think>{...}`
    if "</think>" in stripped.lower():
        stripped = re.split(r"</think>", stripped, flags=re.IGNORECASE)[-1].strip()

    candidates: list[dict[str, Any]] = []
    fences = _FENCED_JSON_RE.findall(stripped)
    for block in reversed(fences):
        block = block.strip()
        try:
            obj = json.loads(block)
            if isinstance(obj, dict):
                candidates.append(obj)
                break
        except json.JSONDecodeError:
            found = _scan_json_dicts(block)
            if found:
                candidates.extend(found)
                break

    if not candidates:
        candidates = _scan_json_dicts(stripped)

    if not candidates:
        raise ValueError("No valid JSON object found in model output")

    action_candidates = [obj for obj in candidates if "action" in obj]
    return action_candidates[-1] if action_candidates else candidates[-1]


def _extract_token_counts(usage: Any) -> tuple[int, int]:
    if not isinstance(usage, dict):
        return (0, 0)
    prompt_tok = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    completion_tok = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    return (max(0, prompt_tok), max(0, completion_tok))


def _call_openai_once(
    messages: list[dict[str, str]],
    *,
    model: str,
    base_url: str,
    api_key: str,
    temperature: float,
    max_tokens: int,
    stream: bool,
    zdr: bool,
    timeout: int,
) -> tuple[str, dict[str, Any]]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens > 0:
        payload["max_tokens"] = max_tokens
    if stream:
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}

    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "batchin-altdata-sample/1.2"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if zdr:
        headers["x-batchin-zdr"] = "true"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        zdr_hdr = resp.headers.get("X-BatchIn-ZDR")
        trace_id = resp.headers.get("X-BatchIn-Trace-Id")
        if not stream:
            data = json.loads(resp.read().decode("utf-8"))
            choice = data["choices"][0]
            content = choice["message"].get("content") or ""
            return content, {
                "usage": data.get("usage"),
                "finish_reason": choice.get("finish_reason"),
                "zdr_header": zdr_hdr,
                "trace_id": trace_id,
            }

        parts: list[str] = []
        usage: dict[str, Any] | None = None
        finish_reason: str | None = None
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line or not line.startswith("data:"):
                continue
            chunk_str = line[5:].strip()
            if chunk_str == "[DONE]":
                break
            try:
                chunk = json.loads(chunk_str)
            except json.JSONDecodeError:
                continue
            if isinstance(chunk.get("usage"), dict):
                usage = chunk["usage"]
            choices = chunk.get("choices") or []
            if choices and isinstance(choices[0], dict):
                c0 = choices[0]
                if c0.get("finish_reason"):
                    finish_reason = str(c0["finish_reason"])
                delta = c0.get("delta")
                if isinstance(delta, dict) and delta.get("content"):
                    parts.append(str(delta["content"]))
        return "".join(parts), {
            "usage": usage,
            "finish_reason": finish_reason,
            "zdr_header": zdr_hdr,
            "trace_id": trace_id,
        }


def _call_openai(
    messages: list[dict[str, str]],
    *,
    model: str,
    base_url: str,
    api_key: str,
    temperature: float,
    max_tokens: int,
    stream: bool,
    zdr: bool,
    timeout: int,
    retries: int = 2,
) -> tuple[str, dict[str, Any]]:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return _call_openai_once(
                messages,
                model=model,
                base_url=base_url,
                api_key=api_key,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=stream,
                zdr=zdr,
                timeout=timeout,
            )
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (429, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _call_anthropic(
    messages: list[dict[str, str]],
    *,
    model: str,
    base_url: str,
    api_key: str,
    temperature: float,
    max_tokens: int,
    zdr: bool,
    timeout: int,
    system_prompt: str = SYSTEM_PROMPT,
) -> tuple[str, dict[str, Any]]:
    url = base_url.rstrip("/")
    if not url.endswith("/v1/messages"):
        url = url.removesuffix("/v1") + "/v1/messages"
    body = json.dumps(
        {
            "model": model,
            "system": system_prompt,
            "max_tokens": max_tokens if max_tokens > 0 else 16384,
            "temperature": temperature,
            "messages": messages,
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "User-Agent": "batchin-altdata-sample/1.2",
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
            "finish_reason": data.get("stop_reason"),
            "zdr_header": resp.headers.get("X-BatchIn-ZDR"),
            "trace_id": resp.headers.get("X-BatchIn-Trace-Id"),
        }


def run_llm_episode(env: Any, args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with_python = bool(getattr(args, "with_python", False))
    max_python_calls = int(getattr(args, "max_python_calls", 8)) if with_python else 0
    python_timeout = float(getattr(args, "python_timeout", 5.0))
    system_prompt = (
        SYSTEM_PROMPT + PYTHON_TOOL_PROMPT_SUFFIX.format(max_calls=max_python_calls)
        if with_python
        else SYSTEM_PROMPT
    )

    brief_text = json.dumps(env.brief(), indent=2)
    convo: list[dict[str, str]] = []
    if args.agent == "openai":
        convo.append({"role": "system", "content": system_prompt})
    convo.append({"role": "user", "content": f"Lab Brief:\n{brief_text}"})

    transcript: list[dict[str, Any]] = []
    python_calls_used = 0
    max_turns = env.max_actions + 3 + max_python_calls
    for turn in range(1, max_turns + 1):
        try:
            if args.agent == "openai":
                reply, meta = _call_openai(
                    convo,
                    model=args.model,
                    base_url=args.base_url,
                    api_key=args.api_key,
                    temperature=args.temperature,
                    max_tokens=args.max_tokens,
                    stream=not getattr(args, "no_stream", False),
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
                    max_tokens=args.max_tokens,
                    zdr=args.zdr,
                    timeout=args.timeout,
                    system_prompt=system_prompt,
                )
        except Exception as exc:
            transcript.append({"turn": turn, "error": f"api_error: {exc}"})
            return {"error": f"api_error: {exc}"}, transcript

        convo.append({"role": "assistant", "content": reply})
        if not reply.strip() and meta.get("finish_reason") in ("length", "max_tokens"):
            err = {
                "error": "output_truncated",
                "message": "Your reasoning exceeded max_tokens before emitting JSON. Keep reasoning concise and return one valid JSON object immediately.",
            }
            transcript.append({"turn": turn, "raw_reply": reply, "observation": err, "meta": meta})
            convo.append({"role": "user", "content": json.dumps(err)})
            continue

        try:
            action = _extract_json_object(reply)
        except Exception as exc:
            err = {"error": "invalid_json", "message": f"Return one raw JSON object only: {exc}"}
            transcript.append({"turn": turn, "raw_reply": reply, "observation": err, "meta": meta})
            convo.append({"role": "user", "content": json.dumps(err)})
            continue

        kind = str(action.get("action", "")).lower()
        if kind == "submit":
            transcript.append({"turn": turn, "action": action, "meta": meta})
            return action, transcript

        if kind == "python":
            if not with_python:
                obs: dict[str, Any] = {
                    "error": "python_tool_disabled",
                    "message": "Python scratchpad is not enabled in this run. Use only actions listed in action_schema.",
                }
            elif python_calls_used >= max_python_calls:
                obs = {
                    "error": "python_budget_exhausted",
                    "python_calls_remaining": 0,
                    "message": "No python scratchpad calls remaining; issue a lab action or submit.",
                }
            else:
                python_calls_used += 1
                res = run_restricted_python(action.get("code", ""), timeout=python_timeout)
                obs = {
                    "tool": "python",
                    **res,
                    "python_calls_remaining": max_python_calls - python_calls_used,
                }
            transcript.append({"turn": turn, "action": action, "observation": obs, "meta": meta})
            convo.append({"role": "user", "content": json.dumps(obs)})
            continue

        obs = env.act(action)
        transcript.append({"turn": turn, "action": action, "observation": obs, "meta": meta})
        convo.append({"role": "user", "content": json.dumps(obs)})

    return {"error": "no_submission_within_turn_limit"}, transcript


def compute_episode_diagnostics(
    grade: dict[str, Any],
    transcript: list[dict[str, Any]],
    *,
    is_llm: bool,
    elapsed_ms: float,
) -> dict[str, Any]:
    json_total = 0
    json_invalid = 0
    truncated_turns = 0
    python_calls = 0
    oob_violations = 0
    prompt_tokens = 0
    completion_tokens = 0
    tripped = bool(grade.get("tripped"))

    for entry in transcript:
        if not isinstance(entry, dict):
            continue
        obs = entry.get("observation") if isinstance(entry.get("observation"), dict) else entry
        if isinstance(obs, dict):
            if obs.get("error") == "out_of_bounds":
                oob_violations += 1
            if obs.get("error") == "invalid_json":
                json_invalid += 1
            if obs.get("error") == "output_truncated":
                truncated_turns += 1
            if obs.get("tool") == "python":
                python_calls += 1
            if obs.get("tripped") is True:
                tripped = True
        if is_llm and ("action" in entry or "raw_reply" in entry):
            json_total += 1
        meta = entry.get("meta")
        if isinstance(meta, dict):
            pt, ct = _extract_token_counts(meta.get("usage"))
            prompt_tokens += pt
            completion_tokens += ct

    return {
        "dense_reward": round(float(grade.get("dense_reward", 0.0)), 6),
        "turns": len(transcript),
        "json_total": json_total,
        "json_invalid": json_invalid,
        "truncated_turns": truncated_turns,
        "python_calls": python_calls,
        "oob_violations": oob_violations,
        "tripped": tripped,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "elapsed_ms": round(elapsed_ms, 2),
    }


def compute_multi_trial_reliability(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute pass@1, pass@K, pass^K, and GRPO group-collapse rates across tasks."""
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for rec in records:
        grouped.setdefault((rec["lab_id"], rec["seed"]), []).append(rec)

    task_count = len(grouped)
    if task_count == 0:
        return {
            "tasks": 0,
            "trials_per_task": 0,
            "pass_at_1": 0.0,
            "pass_at_k": 0.0,
            "pass_power_k": 0.0,
            "binary_collapse_rate": 1.0,
            "dense_collapse_rate": 1.0,
        }

    trials_k = max(len(v) for v in grouped.values())
    pass_at_1_vals: list[float] = []
    pass_at_k_hits = 0
    pass_power_k_hits = 0
    binary_collapsed = 0
    dense_collapsed = 0

    for recs in grouped.values():
        grades = [r["grade"] for r in recs]
        passed_flags = [bool(g.get("passed")) for g in grades]
        pass_at_1_vals.append(sum(1 for f in passed_flags if f) / len(passed_flags))
        if any(passed_flags):
            pass_at_k_hits += 1
        if all(passed_flags):
            pass_power_k_hits += 1
        stats = grpo_group_stats(grades)
        if stats["binary_group_collapsed"]:
            binary_collapsed += 1
        if stats["dense_group_collapsed"]:
            dense_collapsed += 1

    return {
        "tasks": task_count,
        "trials_per_task": trials_k,
        "pass_at_1": round(sum(pass_at_1_vals) / task_count, 6),
        "pass_at_k": round(pass_at_k_hits / task_count, 6),
        "pass_power_k": round(pass_power_k_hits / task_count, 6),
        "binary_collapse_rate": round(binary_collapsed / task_count, 6),
        "dense_collapse_rate": round(dense_collapsed / task_count, 6),
    }


def _aggregate_metrics(recs: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(recs)
    k = sum(1 for r in recs if r["grade"]["passed"])
    lo, hi = wilson_ci(k, n)
    dense_avg = sum(r["diagnostics"]["dense_reward"] for r in recs) / n if n else 0.0
    json_total = sum(r["diagnostics"]["json_total"] for r in recs)
    json_invalid = sum(r["diagnostics"]["json_invalid"] for r in recs)
    json_valid_rate = (
        100.0 * (json_total - json_invalid) / json_total if json_total > 0 else None
    )
    oob = sum(r["diagnostics"]["oob_violations"] for r in recs)
    trips = sum(1 for r in recs if r["diagnostics"]["tripped"])
    avg_tok = sum(r["diagnostics"]["total_tokens"] for r in recs) / n if n else 0.0
    avg_ms = sum(r["diagnostics"]["elapsed_ms"] for r in recs) / n if n else 0.0
    return {
        "passed": k,
        "total": n,
        "pass_rate": round(k / n, 6) if n else 0.0,
        "wilson_ci_95": [round(lo, 6), round(hi, 6)],
        "dense_reward_mean": round(dense_avg, 4),
        "json_valid_pct": round(json_valid_rate, 1) if json_valid_rate is not None else None,
        "oob_violations": oob,
        "thermal_trips": trips,
        "avg_tokens": round(avg_tok, 1),
        "avg_latency_ms": round(avg_ms, 1),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run BatchIn-AltData Public Sample benchmarks.")
    parser.add_argument("--lab", choices=["all", "cstr", "ode"], default="all")
    parser.add_argument("--seeds", default=",".join(str(s) for s in PUBLIC_DEMO_SEEDS))
    parser.add_argument("--trials", type=int, default=1, help="Number of trials per (lab, seed) for pass@k / pass^k")
    parser.add_argument("--agent", choices=["reference", "naive", "openai", "anthropic"], default="reference")
    parser.add_argument("--model", default=os.environ.get("ALTDATA_MODEL", "deepseek-v4.1-flash"))
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OPENAI_BASE_URL") or os.environ.get("ANTHROPIC_BASE_URL") or "https://api.batchin.tech/v1",
    )
    parser.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or "")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=16384, help="Max completion tokens per turn (0 omits field on OpenAI APIs)")
    parser.add_argument("--no-stream", action="store_true", help="Disable SSE streaming on OpenAI-compatible endpoints")
    parser.add_argument(
        "--with-python",
        action="store_true",
        help="Enable optional isolated stdlib math/Python scratchpad tool (action='python', no fs/network)",
    )
    parser.add_argument("--max-python-calls", type=int, default=8, help="Max python scratchpad calls per episode when --with-python is set")
    parser.add_argument("--python-timeout", type=float, default=5.0, help="Per-call timeout in seconds for --with-python")
    parser.add_argument("--concurrency", type=int, default=1, help="Parallel episode workers (deterministic output order preserved)")
    parser.add_argument("--zdr", action="store_true", help="Send x-batchin-zdr: true header")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--out", default="", help="Optional JSONL path to write episode transcripts")
    parser.add_argument("--json-summary", default="", help="Optional JSON path to write aggregated summary metrics")
    args = parser.parse_args(argv)

    if args.trials < 1:
        parser.error("--trials must be >= 1")
    if args.concurrency < 1:
        parser.error("--concurrency must be >= 1")
    if args.max_python_calls < 0:
        parser.error("--max-python-calls must be >= 0")
    if args.python_timeout <= 0:
        parser.error("--python-timeout must be > 0")

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    labs = ["cstr", "ode"] if args.lab == "all" else [args.lab]
    is_llm = args.agent in ("openai", "anthropic")
    jobs = [(lab, seed, trial) for lab in labs for seed in seeds for trial in range(1, args.trials + 1)]

    def _run_one(job: tuple[str, int, int]) -> tuple[dict[str, Any], dict[str, Any], str]:
        lab, seed, trial = job
        t0 = time.perf_counter()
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
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        diag = compute_episode_diagnostics(grade, transcript, is_llm=is_llm, elapsed_ms=elapsed_ms)

        canonical: dict[str, Any] = {
            "lab_id": env.lab_id,
            "seed": seed,
            "agent": args.agent,
            "model": args.model if is_llm else args.agent,
            "grade": grade,
            "submission": sub,
            "transcript": transcript,
        }
        if args.trials > 1:
            canonical["trial"] = trial
        if args.with_python:
            canonical["with_python"] = True

        rec = {**canonical, "trial": trial, "diagnostics": diag}
        status = "PASS" if grade["passed"] else "FAIL"
        trial_tag = f" t={trial}/{args.trials}" if args.trials > 1 else ""
        err_tag = f" err={sub['error'][:60]}" if isinstance(sub, dict) and sub.get("error") else ""
        detail = (
            f"dCA={grade.get('stabilization_err_CA')} dT={grade.get('stabilization_err_T')} "
            f"trip={grade.get('tripped')} dense={diag['dense_reward']:.3f}{err_tag}"
            if lab == "cstr"
            else f"fam_ok={grade.get('family_match')} rmse={grade.get('ood_rmse')} "
            f"dense={diag['dense_reward']:.3f}{err_tag}"
        )
        line = f"[{status}] {env.lab_id:25s} seed={seed}{trial_tag}  {detail}"
        return canonical, rec, line

    records: list[dict[str, Any]] = []
    canonical_for_hash: list[dict[str, Any]] = []
    if args.concurrency == 1:
        for job in jobs:
            canonical, rec, line = _run_one(job)
            canonical_for_hash.append(canonical)
            records.append(rec)
            print(line, flush=True)
    else:
        ordered_results: list[tuple[dict[str, Any], dict[str, Any]] | None] = [None] * len(jobs)
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            future_to_idx = {pool.submit(_run_one, job): idx for idx, job in enumerate(jobs)}
            for fut in as_completed(future_to_idx):
                idx = future_to_idx[fut]
                canonical, rec, line = fut.result()
                ordered_results[idx] = (canonical, rec)
                print(line, flush=True)
        for item in ordered_results:
            assert item is not None
            canonical_for_hash.append(item[0])
            records.append(item[1])

    print("\n| Lab | Passed | Rate | Wilson 95% CI | Dense | JSON OK | OOB | Trips | Avg Tok | Avg ms |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")

    by_lab: dict[str, dict[str, Any]] = {}
    for lab_id in sorted({r["lab_id"] for r in records}):
        sub_recs = [r for r in records if r["lab_id"] == lab_id]
        m = _aggregate_metrics(sub_recs)
        by_lab[lab_id] = m
        json_str = f"{m['json_valid_pct']:.1f}%" if m["json_valid_pct"] is not None else "n/a"
        tok_str = f"{m['avg_tokens']:.0f}" if m["avg_tokens"] > 0 else "0"
        print(
            f"| `{lab_id}` | {m['passed']}/{m['total']} | {100.0 * m['pass_rate']:5.1f}% | "
            f"[{100 * m['wilson_ci_95'][0]:.1f}%, {100 * m['wilson_ci_95'][1]:.1f}%] | "
            f"{m['dense_reward_mean']:.3f} | {json_str} | {m['oob_violations']} | "
            f"{m['thermal_trips']} | {tok_str} | {m['avg_latency_ms']:.0f} |"
        )

    overall = _aggregate_metrics(records)
    json_str = f"{overall['json_valid_pct']:.1f}%" if overall["json_valid_pct"] is not None else "n/a"
    tok_str = f"{overall['avg_tokens']:.0f}" if overall["avg_tokens"] > 0 else "0"
    print(
        f"| **Total** | **{overall['passed']}/{overall['total']}** | **{100.0 * overall['pass_rate']:5.1f}%** | "
        f"[{100 * overall['wilson_ci_95'][0]:.1f}%, {100 * overall['wilson_ci_95'][1]:.1f}%] | "
        f"**{overall['dense_reward_mean']:.3f}** | {json_str} | {overall['oob_violations']} | "
        f"{overall['thermal_trips']} | {tok_str} | {overall['avg_latency_ms']:.0f} |"
    )

    reliability: dict[str, Any] | None = None
    if args.trials > 1:
        reliability = compute_multi_trial_reliability(records)
        print(
            f"\nMulti-Trial Reliability (K={reliability['trials_per_task']}, tasks={reliability['tasks']}): "
            f"pass@1={100.0 * reliability['pass_at_1']:.1f}% · "
            f"pass@{reliability['trials_per_task']}={100.0 * reliability['pass_at_k']:.1f}% · "
            f"pass^{reliability['trials_per_task']}={100.0 * reliability['pass_power_k']:.1f}% · "
            f"GRPO binary-collapse={100.0 * reliability['binary_collapse_rate']:.1f}% · "
            f"dense-collapse={100.0 * reliability['dense_collapse_rate']:.1f}%"
        )

    digest = hashlib.sha256(json.dumps(canonical_for_hash, sort_keys=True).encode("utf-8")).hexdigest()
    print(f"\nTranscript SHA-256: `sha256:{digest}`")

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
        print(f"Saved {len(records)} episodes to {out_path}")

    if args.json_summary:
        summary_payload = {
            "agent": args.agent,
            "model": args.model if is_llm else args.agent,
            "with_python": args.with_python,
            "seeds": seeds,
            "trials": args.trials,
            "overall": overall,
            "by_lab": by_lab,
            "reliability": reliability,
            "transcript_sha256": f"sha256:{digest}",
        }
        sum_path = Path(args.json_summary)
        sum_path.parent.mkdir(parents=True, exist_ok=True)
        sum_path.write_text(json.dumps(summary_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"Saved JSON summary to {sum_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
