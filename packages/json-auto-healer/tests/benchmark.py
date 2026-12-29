#!/usr/bin/env python3
"""Run the 100 Pathological Broken JSON Benchmark in pure Python."""

import json
import sys
import time
from pathlib import Path

# Add src to path
SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

from healer import auto_heal_json


def main():
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "pathological_json_100.json"
    cases = json.loads(fixture_path.read_text(encoding="utf-8"))

    print("================================================================================")
    print("   BatchIn Zero-Token JSON Auto-Healer - 100 Pathological Case Benchmark Suite (Python)")
    print("================================================================================")
    print(f"Loaded {len(cases)} pathological cases across 4 failure categories.")

    std_passed = 0
    healer_passed = 0
    latencies = []

    for c in cases:
        raw = c["raw"]
        schema = c.get("schema")

        # Standard json.loads
        try:
            json.loads(raw)
            std_passed += 1
        except Exception:
            pass

        # Healer
        t0 = time.perf_counter()
        res = auto_heal_json(raw, schema)
        dur_ms = (time.perf_counter() - t0) * 1000
        latencies.append(dur_ms)

        if res.ok and (not schema or res.schema_valid):
            healer_passed += 1
        else:
            print(f"FAILED: {c['id']} - {c['description']}")
            print("RAW:", raw)
            print("FIXES:", res.fixes)
            print("ERRORS:", res.schema_errors)

    latencies.sort()
    avg_lat = sum(latencies) / len(latencies)
    p50 = latencies[int(len(latencies) * 0.5)]
    p95 = latencies[int(len(latencies) * 0.95)]
    p99 = latencies[int(len(latencies) * 0.99)]

    print("--------------------------------------------------------------------------------")
    print(" BENCHMARK RESULTS:")
    print("--------------------------------------------------------------------------------")
    print(f" Standard json.loads Pass Rate : {std_passed} / {len(cases)} ({std_passed / len(cases) * 100:.1f}%)")
    print(f" Auto-Healer Pass Rate         : {healer_passed} / {len(cases)} ({healer_passed / len(cases) * 100:.1f}%)")
    print(f" Average Repair Latency        : {avg_lat:.3f} ms")
    print(f" P50 Latency                   : {p50:.3f} ms")
    print(f" P95 Latency                   : {p95:.3f} ms")
    print(f" P99 Latency                   : {p99:.3f} ms")
    print(f" LLM Tokens Consumed           : 0 Tokens (100% Client-Side Deterministic)")
    print("--------------------------------------------------------------------------------\n")

    if healer_passed != len(cases):
        sys.exit(1)
    print("🎉 ALL 100 PATHOLOGICAL JSON BENCHMARK CASES PASSED WITH 0 EXTRA LLM TOKENS!")


if __name__ == "__main__":
    main()
