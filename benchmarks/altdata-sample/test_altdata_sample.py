"""Automated integrity, anti-spoiler, OOD-disjointness, diagnostics, and adapter tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from adapters import OpenEnvAdapter, build_inspect_samples, load_environment  # noqa: E402
from envs import (  # noqa: E402
    CSTR_CONSTANTS,
    ODE_CONSTANTS,
    PUBLIC_DEMO_SEEDS,
    AltDataSampleRLVREnv,
    CstrKineticsEnv,
    NonlinearOscillatorOodEnv,
    grpo_group_stats,
    solve_cstr_naive,
    solve_cstr_reference,
    solve_ode_naive,
    solve_ode_reference,
)
from run_eval import (  # noqa: E402
    _extract_json_object,
    compute_episode_diagnostics,
    compute_multi_trial_reliability,
    run_llm_episode,
    run_restricted_python,
    wilson_ci,
)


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


def test_budget_enforcement_and_thinking_json_extractor() -> None:
    ode = NonlinearOscillatorOodEnv(1001)
    for _ in range(ODE_CONSTANTS["max_launches"]):
        res = ode.act({"x0": 0.5, "v0": 0.2})
        assert "error" not in res
    assert ode.act({"x0": 0.5, "v0": 0.2})["error"] == "budget_exhausted"

    assert _extract_json_object('```json\n{"action": "submit", "family": "duffing_cubic"}\n```')["action"] == "submit"
    assert _extract_json_object('Thinking...\n{"action": "step", "q": 1.0, "Tc": 320}')["q"] == 1.0
    # Reasoning-model <think> block containing draft JSON must NOT corrupt the final JSON action.
    think_reply = (
        '<think>Maybe I should try {"action": "step", "q": 99.0, "Tc": 400} or {invalid draft}. '
        'No, keep q inside [0.4, 2.0].</think>\n'
        '{"action": "step", "q": 1.25, "Tc": 315.0}'
    )
    extracted = _extract_json_object(think_reply)
    assert extracted["action"] == "step" and extracted["q"] == 1.25 and extracted["Tc"] == 315.0

    # Prose braces before valid JSON object must still parse cleanly.
    prose_reply = 'Note: use {q, Tc} carefully -> {"action": "step", "q": 0.8, "Tc": 300}'
    assert _extract_json_object(prose_reply)["q"] == 0.8

    lo, hi = wilson_ci(10, 10)
    assert 0.7 < lo < hi <= 1.0


def test_diagnostics_and_multi_trial_reliability() -> None:
    transcript = [
        {"turn": 1, "raw_reply": "oops not json", "observation": {"error": "invalid_json"}, "meta": {"usage": {"prompt_tokens": 100, "completion_tokens": 20}}},
        {"turn": 2, "action": {"action": "step", "q": 3.0, "Tc": 320}, "observation": {"error": "out_of_bounds"}, "meta": {"usage": {"input_tokens": 150, "output_tokens": 30}}},
        {"turn": 3, "action": {"action": "submit"}, "meta": {"usage": {"prompt_tokens": 200, "completion_tokens": 50}}},
    ]
    diag = compute_episode_diagnostics(
        {"passed": False, "dense_reward": 0.42, "tripped": True},
        transcript,
        is_llm=True,
        elapsed_ms=123.4,
    )
    assert diag["json_total"] == 3
    assert diag["json_invalid"] == 1
    assert diag["oob_violations"] == 1
    assert diag["tripped"] is True
    assert diag["prompt_tokens"] == 450
    assert diag["completion_tokens"] == 100
    assert diag["total_tokens"] == 550

    records = [
        {"lab_id": "cstr-kinetics-public", "seed": 1001, "grade": {"passed": True, "dense_reward": 1.0}},
        {"lab_id": "cstr-kinetics-public", "seed": 1001, "grade": {"passed": False, "dense_reward": 0.4}},
        {"lab_id": "compositional-ode-public", "seed": 1001, "grade": {"passed": True, "dense_reward": 1.0}},
        {"lab_id": "compositional-ode-public", "seed": 1001, "grade": {"passed": True, "dense_reward": 1.0}},
    ]
    rel = compute_multi_trial_reliability(records)
    assert rel["tasks"] == 2 and rel["trials_per_task"] == 2
    assert rel["pass_at_1"] == 0.75
    assert rel["pass_at_k"] == 1.0
    assert rel["pass_power_k"] == 0.5


def test_rlvr_step_reset_state_and_grpo_dense_reward() -> None:
    env = AltDataSampleRLVREnv("ode", 1001)
    init = env.reset()
    assert "brief" in init and init["turns"] == 0
    st0 = env.state()
    assert st0["lab"] == "ode" and st0["turns"] == 0 and st0["done"] is False

    obs, r0, done, _ = env.step({"action": "launch", "x0": 0.5, "v0": 0.0})
    assert not done and r0 == 0.0 and "observation" in obs
    _, r1, done, info = env.step({
        "action": "submit",
        "family": "duffing_cubic",
        "ood_predictions": [{"x": 0.0, "v": 0.0} for _ in init["brief"]["ood_eval_queries"]],
    })
    assert done and r1 == 0.0
    assert env.state()["done"] is True
    assert 0.0 <= info["dense_reward"] <= 0.95

    g_invalid = CstrKineticsEnv(1001).grade({})
    naive_env = CstrKineticsEnv(1001)
    g_naive = naive_env.grade(solve_cstr_naive(naive_env))
    stats = grpo_group_stats([g_invalid, g_naive])
    assert stats["binary_group_collapsed"] is True
    assert stats["dense_std"] > 0.0
    assert stats["dense_group_collapsed"] is False


def test_openenv_verifiers_and_inspect_adapters() -> None:
    # 1. OpenEnv typed protocol + JSON wire handler
    adapter = OpenEnvAdapter("cstr", 1001, reward_mode="dense")
    r_reset = adapter.handle_message(json.dumps({"op": "reset"}))
    assert r_reset["ok"] is True and r_reset["result"]["done"] is False
    r_state = adapter.handle_message({"op": "state"})
    assert r_state["ok"] is True and r_state["state"]["lab"] == "cstr"
    r_step = adapter.handle_message({"op": "step", "action": {"action": "step", "q": 1.0, "Tc": 315.0}})
    assert r_step["ok"] is True and r_step["result"]["done"] is False
    r_sub = adapter.handle_message({"op": "step", "action": {"action": "submit"}})
    assert r_sub["ok"] is True and r_sub["result"]["done"] is True
    assert 0.0 <= r_sub["result"]["reward"] <= 0.95

    # 2. Prime Intellect `verifiers`-style loader
    taskset = load_environment(lab="all", seeds=(1001, 1002), reward_mode="dense")
    assert len(taskset.dataset) == 4
    cstr_ref_env = CstrKineticsEnv(1001)
    ref_sub = solve_cstr_reference(cstr_ref_env)
    assert taskset.reward_func(json.dumps(ref_sub), {"lab": "cstr", "seed": 1001}) == 1.0
    grp = taskset.evaluate_group("cstr", 1001, [{}, ref_sub])
    assert grp["pass_at_k"] == 1.0 and grp["binary_group_collapsed"] is False

    # 3. UK AISI Inspect AI sample builder
    samples = build_inspect_samples(lab="ode", seeds=(1001, 1002))
    assert len(samples) == 2
    assert samples[0]["id"] == "compositional-ode-public-1001"
    assert samples[0]["metadata"]["seed"] == 1001


def test_restricted_python_sandbox_allows_math_and_blocks_escapes() -> None:
    # Allowed math / statistics / json computation works cleanly.
    res = run_restricted_python(
        "import math, statistics, json\n"
        "vals = [math.exp(-0.5 * i) for i in range(4)]\n"
        "print(json.dumps({'mean': round(statistics.mean(vals), 5)}))\n"
    )
    assert res["ok"] is True, res
    assert json.loads(res["stdout"])["mean"] == round(sum(pow(2.718281828459045, -0.5 * i) for i in range(4)) / 4, 5)

    # Disallowed imports, builtins, and dunder sandbox escapes are blocked.
    for bad in [
        "import os\nprint(os.environ)",
        "from subprocess import run\nrun(['echo', 'hi'])",
        "open('/etc/passwd').read()",
        "eval('1+1')",
        "print(().__class__.__bases__[0].__subclasses__())",
        "__import__('os').listdir('.')",
    ]:
        blocked = run_restricted_python(bad)
        assert blocked["ok"] is False, f"Expected blocked for: {bad!r} -> {blocked}"

    # Infinite loop hits wall timeout cleanly.
    timed = run_restricted_python("while True:\n    pass\n", timeout=0.4)
    assert timed["ok"] is False and "timeout" in timed["error"].lower()

    # Excessive output is truncated cleanly.
    big = run_restricted_python("print('a' * 10000)")
    assert big["ok"] is True and "truncated" in big["stdout"]


def test_with_python_episode_loop_does_not_burn_lab_budget(monkeypatch) -> None:
    import argparse
    import run_eval

    replies = iter([
        '{"action": "launch", "x0": 0.8, "v0": 0.0}',
        '{"action": "python", "code": "import math\\nprint(round(math.sqrt(9.0), 1))"}',
        '{"action": "submit", "family": "duffing_cubic", "ood_predictions": [{"x": 0.0, "v": 0.0}, {"x": 0.0, "v": 0.0}, {"x": 0.0, "v": 0.0}]}',
    ])

    def fake_openai(messages, **kwargs):
        return next(replies), {"usage": {"prompt_tokens": 10, "completion_tokens": 5}, "finish_reason": "stop"}

    monkeypatch.setattr(run_eval, "_call_openai", fake_openai)

    env = NonlinearOscillatorOodEnv(1001)
    args = argparse.Namespace(
        agent="openai",
        model="mock",
        base_url="http://localhost:0/v1",
        api_key="",
        temperature=0.0,
        max_tokens=1024,
        no_stream=True,
        zdr=False,
        timeout=10,
        with_python=True,
        max_python_calls=3,
        python_timeout=3.0,
    )
    sub, transcript = run_llm_episode(env, args)
    assert sub["action"] == "submit"
    assert len(env.history) == 1  # Python call did not consume lab launches
    py_turn = transcript[1]
    assert py_turn["observation"]["tool"] == "python"
    assert py_turn["observation"]["ok"] is True
    assert py_turn["observation"]["stdout"].strip() == "3.0"
    assert py_turn["observation"]["python_calls_remaining"] == 2
    diag = compute_episode_diagnostics(env.grade(sub), transcript, is_llm=True, elapsed_ms=10.0)
    assert diag["python_calls"] == 1

