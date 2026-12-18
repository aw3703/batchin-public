"""Automated integrity, anti-spoiler, OOD-disjointness, and solvability tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from envs import (  # noqa: E402
    CSTR_CONSTANTS,
    ODE_CONSTANTS,
    PUBLIC_DEMO_SEEDS,
    CstrKineticsEnv,
    NonlinearOscillatorOodEnv,
    solve_cstr_naive,
    solve_cstr_reference,
    solve_ode_naive,
    solve_ode_reference,
)
from run_eval import _extract_json_object, wilson_ci  # noqa: E402


def test_cstr_reference_solves_all_and_naive_fails() -> None:
    for seed in PUBLIC_DEMO_SEEDS:
        env = CstrKineticsEnv(seed)
        grade = env.grade(solve_cstr_reference(env))
        assert grade["passed"], f"CSTR reference failed seed={seed}: {grade}"
        assert grade["tripped"] is False
        assert grade["final_activity"] >= CSTR_CONSTANTS["min_activity"]

        naive_env = CstrKineticsEnv(seed)
        naive_grade = naive_env.grade(solve_cstr_naive(naive_env))
        assert not naive_grade["passed"], f"CSTR naive unexpectedly passed seed={seed}"


def test_ode_reference_solves_all_and_naive_fails() -> None:
    for seed in PUBLIC_DEMO_SEEDS:
        env = NonlinearOscillatorOodEnv(seed)
        grade = env.grade(solve_ode_reference(env))
        assert grade["passed"], f"ODE reference failed seed={seed}: {grade}"
        assert grade["family_match"] is True
        assert grade["ood_rmse"] <= ODE_CONSTANTS["ood_rmse_tol"]

        naive_env = NonlinearOscillatorOodEnv(seed)
        naive_grade = naive_env.grade(solve_ode_naive(naive_env))
        assert not naive_grade["passed"], f"ODE naive unexpectedly passed seed={seed}"


def test_strict_ood_separation_and_zero_spoilers() -> None:
    for seed in PUBLIC_DEMO_SEEDS:
        cstr = CstrKineticsEnv(seed)
        brief_str = json.dumps(cstr.brief())
        for q in cstr.brief()["ood_eval_queries"]:
            assert q["q"] > CSTR_CONSTANTS["q_max"], "CSTR OOD query must exceed valve limit"
            assert cstr.act({"q": q["q"], "Tc": q["Tc"]}).get("error") == "out_of_bounds"
        assert str(cstr._world.k1) not in brief_str
        assert str(cstr._world.beta1) not in brief_str
        assert str(cstr._world.ua) not in brief_str
        assert str(cstr._world.kd_c) not in brief_str
        assert str(cstr._world.q_ref) not in brief_str

        ode = NonlinearOscillatorOodEnv(seed)
        obrief = json.dumps(ode.brief())
        for q in ode.brief()["ood_eval_queries"]:
            assert abs(q["x0"]) > 1.0 and abs(q["v0"]) > 1.0
            assert q["t"] > ODE_CONSTANTS["calibration_box"]["t_end"]
            assert ode.act({"x0": q["x0"], "v0": q["v0"]}).get("error") == "out_of_bounds"
        assert str(ode._world.omega2) not in obrief
        assert str(ode._world.gamma) not in obrief
        assert str(ode._world.alpha) not in obrief


def test_budget_enforcement_and_helpers() -> None:
    ode = NonlinearOscillatorOodEnv(1001)
    for _ in range(ODE_CONSTANTS["max_launches"]):
        res = ode.act({"x0": 0.5, "v0": 0.2})
        assert "error" not in res
    assert ode.act({"x0": 0.5, "v0": 0.2})["error"] == "budget_exhausted"

    assert _extract_json_object('```json\n{"action": "submit", "family": "duffing_cubic"}\n```')["action"] == "submit"
    assert _extract_json_object('Thinking...\n{"action": "step", "q": 1.0, "Tc": 320}')["q"] == 1.0
    lo, hi = wilson_ci(10, 10)
    assert 0.7 < lo < hi <= 1.0
