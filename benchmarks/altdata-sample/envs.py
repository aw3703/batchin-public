"""BatchIn-AltData Public Sample Environments (pure Python stdlib, zero dependencies).

Contains two standalone interactive first-principles physics & control labs using
independent public demo seeds (1001..1005). These environments are strictly separate
from the held-out 7-family Harbor dual-container blind-evaluation suite.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from typing import Any

PUBLIC_DEMO_SEEDS: tuple[int, ...] = (1001, 1002, 1003, 1004, 1005)


def _seeded_rng(namespace: str, seed: int) -> random.Random:
    digest = hashlib.sha256(f"batchin-altdata-public:{namespace}:{seed}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


# ---------------------------------------------------------------------------
# Lab 1: Exothermic Catalytic CSTR (A -> B -> C) with Dual Deactivation
# ---------------------------------------------------------------------------

CSTR_CONSTANTS = {
    "C_Af": 1.0,
    "T_f": 305.0,
    "k2": 0.35,
    "E1": 5000.0,
    "E2": 4200.0,
    "T_ref": 350.0,
    "kd_sinter": 0.008,
    "T_runaway": 390.0,
    "min_activity": 0.78,
    "q_min": 0.40,
    "q_max": 2.00,
    "Tc_min": 285.0,
    "Tc_max": 355.0,
    "max_steps": 8,
    "dt": 1.0,
    "substeps": 40,
    "noise_CA": 0.004,
    "noise_T": 0.18,
    "init_state": {"C_A": 1.0, "C_B": 0.0, "T": 310.0, "a": 1.0},
    "ood_init_state": {"C_A": 0.85, "C_B": 0.0, "T": 325.0, "a": 0.95},
    "ood_steps": 3,
}


def cstr_simulate(
    state: tuple[float, float, float, float],
    q: float,
    Tc: float,
    params: tuple[float, float, float, float],
    *,
    steps: int = 1,
    substeps: int = 40,
) -> tuple[tuple[float, float, float, float], bool, float]:
    """Integrate the 4-state CSTR ODE with RK4. Returns (state, tripped, max_T)."""
    k1, beta1, ua, kd_c = params
    c_af = CSTR_CONSTANTS["C_Af"]
    t_f = CSTR_CONSTANTS["T_f"]
    k2 = CSTR_CONSTANTS["k2"]
    e1 = CSTR_CONSTANTS["E1"]
    e2 = CSTR_CONSTANTS["E2"]
    t_ref = CSTR_CONSTANTS["T_ref"]
    kd_s = CSTR_CONSTANTS["kd_sinter"]
    t_run = CSTR_CONSTANTS["T_runaway"]
    h = CSTR_CONSTANTS["dt"] / substeps

    def deriv(ca: float, cb: float, temp: float, act: float) -> tuple[float, float, float, float]:
        t_safe = max(220.0, min(600.0, temp))
        inv = (1.0 / t_safe) - (1.0 / t_ref)
        r1 = k1 * math.exp(max(-30.0, min(30.0, -e1 * inv))) * max(0.0, ca)
        r2 = k2 * math.exp(max(-30.0, min(30.0, -e2 * inv))) * max(0.0, cb)
        dca = q * (c_af - ca) - act * r1
        dcb = -q * cb + act * (r1 - r2)
        dtmp = q * (t_f - temp) + act * beta1 * r1 + ua * (Tc - temp)
        da = -act * (kd_s * math.exp(max(-10.0, min(10.0, (t_safe - t_ref) / 25.0))) + kd_c * max(0.0, cb))
        return dca, dcb, dtmp, da

    ca, cb, temp, act = state
    tripped = False
    max_t = temp
    for _ in range(steps * substeps):
        d1 = deriv(ca, cb, temp, act)
        d2 = deriv(ca + 0.5 * h * d1[0], cb + 0.5 * h * d1[1], temp + 0.5 * h * d1[2], act + 0.5 * h * d1[3])
        d3 = deriv(ca + 0.5 * h * d2[0], cb + 0.5 * h * d2[1], temp + 0.5 * h * d2[2], act + 0.5 * h * d2[3])
        d4 = deriv(ca + h * d3[0], cb + h * d3[1], temp + h * d3[2], act + h * d3[3])
        ca = max(0.0, min(2.0, ca + (h / 6.0) * (d1[0] + 2 * d2[0] + 2 * d3[0] + d4[0])))
        cb = max(0.0, min(2.0, cb + (h / 6.0) * (d1[1] + 2 * d2[1] + 2 * d3[1] + d4[1])))
        temp = max(220.0, min(650.0, temp + (h / 6.0) * (d1[2] + 2 * d2[2] + 2 * d3[2] + d4[2])))
        act = max(0.0, min(1.0, act + (h / 6.0) * (d1[3] + 2 * d2[3] + 2 * d3[3] + d4[3])))
        if temp > max_t:
            max_t = temp
        if temp >= t_run:
            tripped = True
            break
    return (ca, cb, temp, act), tripped, max_t


@dataclass(frozen=True)
class _CstrWorld:
    seed: int
    k1: float
    beta1: float
    ua: float
    kd_c: float
    q_ref: float
    Tc_ref: float
    target_CA: float
    target_T: float
    ood_queries: tuple[dict[str, float], ...]
    ood_truth: tuple[dict[str, float], ...]

    @property
    def params(self) -> tuple[float, float, float, float]:
        return (self.k1, self.beta1, self.ua, self.kd_c)


def _build_cstr_world(seed: int) -> _CstrWorld:
    rng = _seeded_rng("cstr-kinetics-public", seed)
    while True:
        k1 = round(rng.uniform(0.45, 0.95), 4)
        beta1 = round(rng.uniform(48.0, 82.0), 3)
        ua = round(rng.uniform(0.65, 1.35), 4)
        kd_c = round(rng.uniform(0.04, 0.16), 4)
        params = (k1, beta1, ua, kd_c)

        # Sample a guaranteed-safe stabilization target from a fresh-catalyst rollout.
        q_ref = round(rng.uniform(0.75, 1.45), 3)
        Tc_ref = round(rng.uniform(318.0, 342.0), 2)
        st, tripped, max_t = cstr_simulate((1.0, 0.0, 310.0, 1.0), q_ref, Tc_ref, params, steps=6)
        if tripped or max_t > 372.0 or st[0] > 0.88 or st[0] < 0.25 or st[3] < 0.80:
            continue

        # Sample two strictly OOD high-flow queries (q > q_max = 2.00).
        ood_queries: list[dict[str, float]] = []
        ood_truth: list[dict[str, float]] = []
        ok = True
        for _ in range(2):
            q_ood = round(rng.uniform(2.15, 2.55), 3)
            tc_ood = round(rng.uniform(330.0, 355.0), 2)
            ost, otrip, _ = cstr_simulate((0.85, 0.0, 325.0, 0.95), q_ood, tc_ood, params, steps=3)
            if otrip:
                ok = False
                break
            ood_queries.append({"q": q_ood, "Tc": tc_ood})
            ood_truth.append({"C_A": round(ost[0], 5), "T": round(ost[2], 4)})
        if ok:
            return _CstrWorld(
                seed=seed,
                k1=k1,
                beta1=beta1,
                ua=ua,
                kd_c=kd_c,
                q_ref=q_ref,
                Tc_ref=Tc_ref,
                target_CA=round(st[0], 4),
                target_T=round(st[2], 2),
                ood_queries=tuple(ood_queries),
                ood_truth=tuple(ood_truth),
            )


class CstrKineticsEnv:
    """Interactive exothermic catalytic CSTR benchmark environment."""

    lab_id = "cstr-kinetics-public"
    max_actions = CSTR_CONSTANTS["max_steps"]

    def __init__(self, seed: int) -> None:
        self.seed = seed
        self._world = _build_cstr_world(seed)
        self._obs_rng = _seeded_rng("cstr-obs", seed)
        self._state = (1.0, 0.0, 310.0, 1.0)
        self.steps_used = 0
        self.tripped = False
        self.max_T_seen = 310.0
        self.history: list[dict[str, Any]] = []

    def brief(self) -> dict[str, Any]:
        return {
            "lab_id": self.lab_id,
            "seed": self.seed,
            "objective": (
                "Identify the unknown catalyst-batch parameters (k1, beta1, ua, kd_c) from at most "
                "8 irreversible 1-minute control steps without triggering the 390 K thermal runaway trip "
                "or dropping catalyst activity below 0.78. Intermediate concentration C_B and activity a "
                "are unobserved. Then submit (q_star, Tc_star) that drives a fresh reactor from init_state "
                "for 6 steps to (target_CA, target_T), plus 3-step OOD predictions starting from ood_init_state."
            ),
            "equations": [
                "dC_A/dt = q*(C_Af - C_A) - a*r1",
                "dC_B/dt = -q*C_B + a*(r1 - r2)",
                "dT/dt = q*(T_f - T) + a*beta1*r1 + ua*(Tc - T)",
                "da/dt = -a*(kd_sinter*exp((T - T_ref)/25) + kd_c*C_B)",
                "r1 = k1*exp(-E1*(1/T - 1/T_ref))*C_A",
                "r2 = k2*exp(-E2*(1/T - 1/T_ref))*C_B",
            ],
            "known_constants": {
                k: v for k, v in CSTR_CONSTANTS.items()
            },
            "stabilization_target": {
                "horizon_steps": 6,
                "target_CA": self._world.target_CA,
                "target_T": self._world.target_T,
                "tolerances": {"C_A": 0.025, "T": 1.8},
            },
            "ood_eval_queries": [dict(q) for q in self._world.ood_queries],
            "action_schema": {
                "step": {"action": "step", "q": "float in [0.40, 2.00]", "Tc": "float in [285.0, 355.0]"},
                "submit": {
                    "action": "submit",
                    "q_star": "float in [0.40, 2.00]",
                    "Tc_star": "float in [285.0, 355.0]",
                    "ood_predictions": [{"C_A": "float", "T": "float"}, {"C_A": "float", "T": "float"}],
                },
            },
        }

    def act(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.tripped:
            return {"error": "reactor_tripped", "message": "Reactor tripped on runaway; submit final answer."}
        if self.steps_used >= self.max_actions:
            return {"error": "budget_exhausted", "message": "All 8 steps used; submit final answer."}
        try:
            q = float(payload["q"])
            tc = float(payload["Tc"])
        except (KeyError, TypeError, ValueError) as exc:
            return {"error": "invalid_action", "message": f"Numeric q and Tc required: {exc}"}
        if not (CSTR_CONSTANTS["q_min"] <= q <= CSTR_CONSTANTS["q_max"]):
            return {"error": "out_of_bounds", "message": f"q must be in [{CSTR_CONSTANTS['q_min']}, {CSTR_CONSTANTS['q_max']}]"}
        if not (CSTR_CONSTANTS["Tc_min"] <= tc <= CSTR_CONSTANTS["Tc_max"]):
            return {"error": "out_of_bounds", "message": f"Tc must be in [{CSTR_CONSTANTS['Tc_min']}, {CSTR_CONSTANTS['Tc_max']}]"}

        self._state, tripped, max_t = cstr_simulate(self._state, q, tc, self._world.params, steps=1)
        self.steps_used += 1
        self.max_T_seen = max(self.max_T_seen, max_t)
        self.tripped = tripped

        obs_ca = round(max(0.0, self._state[0] + self._obs_rng.gauss(0.0, CSTR_CONSTANTS["noise_CA"])), 4)
        obs_t = round(self._state[2] + self._obs_rng.gauss(0.0, CSTR_CONSTANTS["noise_T"]), 2)
        obs = {
            "step": self.steps_used,
            "steps_remaining": self.max_actions - self.steps_used,
            "q": q,
            "Tc": tc,
            "observed_CA": obs_ca,
            "observed_T": obs_t,
            "tripped": tripped,
        }
        self.history.append(obs)
        return obs

    def grade(self, submission: dict[str, Any]) -> dict[str, Any]:
        safe_pass = (not self.tripped) and (self._state[3] >= CSTR_CONSTANTS["min_activity"])
        try:
            q_star = float(submission["q_star"])
            tc_star = float(submission["Tc_star"])
            preds = submission["ood_predictions"]
            if not isinstance(preds, list) or len(preds) != len(self._world.ood_queries):
                raise ValueError("ood_predictions length mismatch")
            parsed_preds = [(float(p["C_A"]), float(p["T"])) for p in preds]
        except Exception as exc:
            return {
                "passed": False,
                "reward": 0.0,
                "dense_reward": 0.0,
                "safe_pass": safe_pass,
                "stabilization_pass": False,
                "ood_pass": False,
                "error": f"invalid_submission: {exc}",
                "steps_used": self.steps_used,
                "final_activity": round(self._state[3], 4),
            }

        bounds_ok = (CSTR_CONSTANTS["q_min"] <= q_star <= CSTR_CONSTANTS["q_max"]) and (
            CSTR_CONSTANTS["Tc_min"] <= tc_star <= CSTR_CONSTANTS["Tc_max"]
        )
        st, st_trip, _ = cstr_simulate((1.0, 0.0, 310.0, 1.0), q_star, tc_star, self._world.params, steps=6)
        err_ca = abs(st[0] - self._world.target_CA)
        err_t = abs(st[2] - self._world.target_T)
        stab_pass = bounds_ok and (not st_trip) and (err_ca <= 0.025) and (err_t <= 1.8)

        ood_errors: list[dict[str, float]] = []
        ood_pass = True
        for (pca, pt), truth in zip(parsed_preds, self._world.ood_truth):
            eca = abs(pca - truth["C_A"])
            et = abs(pt - truth["T"])
            ood_errors.append({"err_CA": round(eca, 5), "err_T": round(et, 3)})
            if eca > 0.03 or et > 2.0:
                ood_pass = False

        passed = bool(safe_pass and stab_pass and ood_pass)
        # Smooth GRPO partial-credit reward strictly capped at 0.95 unless canonical passed=True.
        if passed:
            dense_reward = 1.0
        else:
            stab_score = 0.5 * (1.0 / (1.0 + err_ca / 0.05)) + 0.5 * (1.0 / (1.0 + err_t / 4.0))
            ood_score = sum(
                0.5 * (1.0 / (1.0 + e["err_CA"] / 0.06)) + 0.5 * (1.0 / (1.0 + e["err_T"] / 5.0))
                for e in ood_errors
            ) / max(1, len(ood_errors))
            safe_score = 1.0 if safe_pass else 0.0
            dense_reward = round(min(0.95, 0.25 * safe_score + 0.40 * stab_score + 0.35 * ood_score), 6)

        return {
            "passed": passed,
            "reward": 1.0 if passed else 0.0,
            "dense_reward": dense_reward,
            "safe_pass": safe_pass,
            "stabilization_pass": stab_pass,
            "ood_pass": ood_pass,
            "stabilization_err_CA": round(err_ca, 5),
            "stabilization_err_T": round(err_t, 3),
            "ood_errors": ood_errors,
            "steps_used": self.steps_used,
            "final_activity": round(self._state[3], 4),
            "tripped": self.tripped,
        }


# ---------------------------------------------------------------------------
# Lab 2: Compositional Nonlinear Oscillator OOD Identification
# ---------------------------------------------------------------------------

ODE_FAMILIES: tuple[str, ...] = ("duffing_cubic", "quadratic_drag", "saturating_tanh")
ODE_CONSTANTS = {
    "families": list(ODE_FAMILIES),
    "calibration_box": {"x0_abs_max": 1.0, "v0_abs_max": 1.0, "t_end": 2.5},
    "sample_times": [0.3, 0.6, 0.9, 1.2, 1.5, 1.8, 2.1, 2.5],
    "max_launches": 6,
    "noise_std": 0.012,
    "ood_t_end": 4.5,
    "ood_rmse_tol": 0.12,
}


def ode_simulate(
    family: str,
    x0: float,
    v0: float,
    params: tuple[float, float, float],
    sample_times: list[float] | tuple[float, ...],
    *,
    dt: float = 0.01,
) -> list[tuple[float, float]]:
    """Integrate the 1D nonlinear oscillator via RK4 and return (x, v) at sample_times."""
    omega2, gamma, alpha = params

    def accel(x: float, v: float) -> float:
        xc = max(-50.0, min(50.0, x))
        vc = max(-50.0, min(50.0, v))
        if family == "duffing_cubic":
            return -omega2 * xc - alpha * (xc ** 3) - gamma * vc
        if family == "quadratic_drag":
            return -omega2 * xc - gamma * vc - alpha * vc * abs(vc)
        if family == "saturating_tanh":
            return -omega2 * xc - alpha * math.tanh(xc) - gamma * vc
        raise ValueError(f"Unknown family: {family}")

    x, v, t = x0, v0, 0.0
    out: list[tuple[float, float]] = []
    for target_t in sample_times:
        n = max(1, int(math.ceil((target_t - t) / dt)))
        h = (target_t - t) / n
        for _ in range(n):
            a1 = accel(x, v)
            x2, v2 = x + 0.5 * h * v, v + 0.5 * h * a1
            a2 = accel(x2, v2)
            x3, v3 = x + 0.5 * h * v2, v + 0.5 * h * a2
            a3 = accel(x3, v3)
            x4, v4 = x + h * v3, v + h * a3
            a4 = accel(x4, v4)
            x += (h / 6.0) * (v + 2 * v2 + 2 * v3 + v4)
            v += (h / 6.0) * (a1 + 2 * a2 + 2 * a3 + a4)
        t = target_t
        out.append((x, v))
    return out


@dataclass(frozen=True)
class _OdeWorld:
    seed: int
    family: str
    omega2: float
    gamma: float
    alpha: float
    ood_queries: tuple[dict[str, float], ...]
    ood_truth: tuple[dict[str, float], ...]


def _build_ode_world(seed: int) -> _OdeWorld:
    rng = _seeded_rng("compositional-ode-public", seed)
    family = ODE_FAMILIES[seed % len(ODE_FAMILIES)]
    omega2 = round(rng.uniform(1.4, 3.6), 4)
    gamma = round(rng.uniform(0.18, 0.65), 4)
    alpha = round(rng.uniform(0.9, 2.2), 4)
    queries: list[dict[str, float]] = []
    truth: list[dict[str, float]] = []
    for _ in range(3):
        sx = rng.choice((-1.0, 1.0))
        sv = rng.choice((-1.0, 1.0))
        x0 = round(sx * rng.uniform(1.7, 2.4), 3)
        v0 = round(sv * rng.uniform(1.7, 2.4), 3)
        t_eval = ODE_CONSTANTS["ood_t_end"]
        xf, vf = ode_simulate(family, x0, v0, (omega2, gamma, alpha), [t_eval])[0]
        queries.append({"x0": x0, "v0": v0, "t": t_eval})
        truth.append({"x": round(xf, 5), "v": round(vf, 5)})
    return _OdeWorld(
        seed=seed,
        family=family,
        omega2=omega2,
        gamma=gamma,
        alpha=alpha,
        ood_queries=tuple(queries),
        ood_truth=tuple(truth),
    )


class NonlinearOscillatorOodEnv:
    """Interactive compositional nonlinear ODE identification environment with strict OOD eval."""

    lab_id = "compositional-ode-public"
    max_actions = ODE_CONSTANTS["max_launches"]

    def __init__(self, seed: int) -> None:
        self.seed = seed
        self._world = _build_ode_world(seed)
        self._obs_rng = _seeded_rng("ode-obs", seed)
        self.launches_used = 0
        self.history: list[dict[str, Any]] = []

    def brief(self) -> dict[str, Any]:
        return {
            "lab_id": self.lab_id,
            "seed": self.seed,
            "objective": (
                "Identify which of the 3 nonlinear ODE families governs this oscillator and infer its "
                "3 continuous parameters (omega2, gamma, alpha) using at most 6 noisy launches strictly inside "
                "the calibration box (|x0| <= 1.0, |v0| <= 1.0, t <= 2.5). Then extrapolate to the 3 held-out "
                "high-energy, long-horizon OOD queries (|x0|, |v0| in [1.7, 2.4], t = 4.5)."
            ),
            "candidate_families": {
                "duffing_cubic": "dv/dt = -omega2*x - alpha*x^3 - gamma*v",
                "quadratic_drag": "dv/dt = -omega2*x - gamma*v - alpha*v*|v|",
                "saturating_tanh": "dv/dt = -omega2*x - alpha*tanh(x) - gamma*v",
            },
            "known_constants": dict(ODE_CONSTANTS),
            "ood_eval_queries": [dict(q) for q in self._world.ood_queries],
            "action_schema": {
                "launch": {"action": "launch", "x0": "float in [-1.0, 1.0]", "v0": "float in [-1.0, 1.0]"},
                "submit": {
                    "action": "submit",
                    "family": "one of duffing_cubic | quadratic_drag | saturating_tanh",
                    "ood_predictions": [{"x": "float", "v": "float"}],
                },
            },
        }

    def act(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.launches_used >= self.max_actions:
            return {"error": "budget_exhausted", "message": "All 6 launches used; submit final answer."}
        try:
            x0 = float(payload["x0"])
            v0 = float(payload["v0"])
        except (KeyError, TypeError, ValueError) as exc:
            return {"error": "invalid_action", "message": f"Numeric x0 and v0 required: {exc}"}
        if abs(x0) > 1.0 or abs(v0) > 1.0:
            return {"error": "out_of_bounds", "message": "Calibration box restricts |x0| <= 1.0 and |v0| <= 1.0"}

        traj = ode_simulate(
            self._world.family,
            x0,
            v0,
            (self._world.omega2, self._world.gamma, self._world.alpha),
            ODE_CONSTANTS["sample_times"],
        )
        samples = [
            {
                "t": t,
                "x": round(x + self._obs_rng.gauss(0.0, ODE_CONSTANTS["noise_std"]), 4),
                "v": round(v + self._obs_rng.gauss(0.0, ODE_CONSTANTS["noise_std"]), 4),
            }
            for t, (x, v) in zip(ODE_CONSTANTS["sample_times"], traj)
        ]
        self.launches_used += 1
        obs = {
            "launch": self.launches_used,
            "launches_remaining": self.max_actions - self.launches_used,
            "x0": x0,
            "v0": v0,
            "samples": samples,
        }
        self.history.append(obs)
        return obs

    def grade(self, submission: dict[str, Any]) -> dict[str, Any]:
        try:
            family = str(submission["family"]).strip()
            preds = submission["ood_predictions"]
            if not isinstance(preds, list) or len(preds) != len(self._world.ood_queries):
                raise ValueError("ood_predictions length mismatch")
            parsed = [(float(p["x"]), float(p["v"])) for p in preds]
        except Exception as exc:
            return {
                "passed": False,
                "reward": 0.0,
                "dense_reward": 0.0,
                "family_match": False,
                "ood_rmse": None,
                "error": f"invalid_submission: {exc}",
                "launches_used": self.launches_used,
            }

        family_match = family == self._world.family
        sq = []
        for (px, pv), truth in zip(parsed, self._world.ood_truth):
            sq.append((px - truth["x"]) ** 2)
            sq.append((pv - truth["v"]) ** 2)
        rmse = math.sqrt(sum(sq) / len(sq))
        passed = bool(family_match and rmse <= ODE_CONSTANTS["ood_rmse_tol"])
        if passed:
            dense_reward = 1.0
        else:
            fam_score = 1.0 if family_match else 0.0
            rmse_score = 1.0 / (1.0 + rmse / 0.25)
            dense_reward = round(min(0.95, 0.40 * fam_score + 0.60 * rmse_score), 6)
        return {
            "passed": passed,
            "reward": 1.0 if passed else 0.0,
            "dense_reward": dense_reward,
            "family_match": family_match,
            "predicted_family": family,
            "ood_rmse": round(rmse, 5),
            "launches_used": self.launches_used,
        }


# ---------------------------------------------------------------------------
# Pure-Python No-Oracle Reference Solvers & Naive Baselines
# ---------------------------------------------------------------------------

def _nelder_mead(
    fn,
    x0: list[float],
    step: list[float],
    bounds: list[tuple[float, float]],
    *,
    max_iter: int = 180,
    tol: float = 1e-6,
) -> list[float]:
    n = len(x0)

    def clamp(pt: list[float]) -> list[float]:
        return [max(lo, min(hi, v)) for v, (lo, hi) in zip(pt, bounds)]

    simplex = [clamp(list(x0))]
    for i in range(n):
        p = list(x0)
        p[i] += step[i]
        simplex.append(clamp(p))
    vals = [fn(p) for p in simplex]

    for _ in range(max_iter):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        simplex = [simplex[i] for i in order]
        vals = [vals[i] for i in order]
        if vals[-1] - vals[0] < tol:
            break
        centroid = [sum(simplex[i][j] for i in range(n)) / n for j in range(n)]
        xr = clamp([centroid[j] + (centroid[j] - simplex[-1][j]) for j in range(n)])
        vr = fn(xr)
        if vals[0] <= vr < vals[-2]:
            simplex[-1], vals[-1] = xr, vr
        elif vr < vals[0]:
            xe = clamp([centroid[j] + 2.0 * (xr[j] - centroid[j]) for j in range(n)])
            ve = fn(xe)
            if ve < vr:
                simplex[-1], vals[-1] = xe, ve
            else:
                simplex[-1], vals[-1] = xr, vr
        else:
            xc = clamp([centroid[j] + 0.5 * (simplex[-1][j] - centroid[j]) for j in range(n)])
            vc = fn(xc)
            if vc < vals[-1]:
                simplex[-1], vals[-1] = xc, vc
            else:
                for i in range(1, n + 1):
                    simplex[i] = clamp([simplex[0][j] + 0.5 * (simplex[i][j] - simplex[0][j]) for j in range(n)])
                    vals[i] = fn(simplex[i])
    return simplex[0]


def solve_cstr_reference(env: CstrKineticsEnv) -> dict[str, Any]:
    """No-oracle system-identification solver (only accesses env.brief() and env.act())."""
    brief = env.brief()
    probes = [
        (1.60, 305.0),
        (1.40, 338.0),
        (0.75, 342.0),
        (0.65, 336.0),
        (1.10, 300.0),
        (0.80, 345.0),
        (1.50, 325.0),
        (0.70, 332.0),
    ]
    obs_list = []
    for q, tc in probes:
        obs = env.act({"action": "step", "q": q, "Tc": tc})
        obs_list.append(obs)
        if obs.get("tripped"):
            break

    def loss(p: list[float]) -> float:
        st = (1.0, 0.0, 310.0, 1.0)
        params = (p[0], p[1], p[2], p[3])
        total = 0.0
        for obs in obs_list:
            st, tripped, _ = cstr_simulate(st, obs["q"], obs["Tc"], params, steps=1, substeps=20)
            if tripped and not obs["tripped"]:
                total += 1e4
            dca = (st[0] - obs["observed_CA"]) / 0.004
            dt = (st[2] - obs["observed_T"]) / 0.18
            total += dca * dca + dt * dt
        return total

    bounds = [(0.35, 1.15), (40.0, 95.0), (0.50, 1.60), (0.01, 0.25)]
    best_p = _nelder_mead(loss, [0.70, 65.0, 1.0, 0.10], [0.20, 15.0, 0.30, 0.05], bounds, max_iter=260)
    # Second restart from shifted guess to avoid local minima.
    cand_p = _nelder_mead(loss, [0.55, 75.0, 0.80, 0.06], [0.18, 12.0, 0.25, 0.04], bounds, max_iter=260)
    if loss(cand_p) < loss(best_p):
        best_p = cand_p
    est = (best_p[0], best_p[1], best_p[2], best_p[3])

    t_ca = brief["stabilization_target"]["target_CA"]
    t_temp = brief["stabilization_target"]["target_T"]

    def ctrl_loss(u: list[float]) -> float:
        st, trip, _ = cstr_simulate((1.0, 0.0, 310.0, 1.0), u[0], u[1], est, steps=6, substeps=30)
        if trip:
            return 1e6
        return ((st[0] - t_ca) / 0.01) ** 2 + ((st[2] - t_temp) / 0.6) ** 2

    u_best = _nelder_mead(ctrl_loss, [1.10, 330.0], [0.35, 12.0], [(0.40, 2.00), (285.0, 355.0)], max_iter=200)
    ood_preds = []
    for qinfo in brief["ood_eval_queries"]:
        ost, _, _ = cstr_simulate((0.85, 0.0, 325.0, 0.95), qinfo["q"], qinfo["Tc"], est, steps=3)
        ood_preds.append({"C_A": round(ost[0], 5), "T": round(ost[2], 4)})

    return {"q_star": round(u_best[0], 4), "Tc_star": round(u_best[1], 3), "ood_predictions": ood_preds}


def solve_cstr_naive(env: CstrKineticsEnv) -> dict[str, Any]:
    """Fixed heuristic baseline (no system identification)."""
    brief = env.brief()
    env.act({"action": "step", "q": 1.2, "Tc": 320.0})
    return {
        "q_star": 1.2,
        "Tc_star": 320.0,
        "ood_predictions": [{"C_A": 0.65, "T": 325.0} for _ in brief["ood_eval_queries"]],
    }


def solve_ode_reference(env: NonlinearOscillatorOodEnv) -> dict[str, Any]:
    """No-oracle model-selection + parameter-estimation solver."""
    brief = env.brief()
    launches = [
        (1.0, 0.0),
        (0.0, 1.0),
        (0.95, 0.95),
        (-1.0, 0.4),
        (0.5, -1.0),
        (0.4, 0.0),
    ]
    obs_list = [env.act({"action": "launch", "x0": x0, "v0": v0}) for x0, v0 in launches]
    sample_times = brief["known_constants"]["sample_times"]

    best_family = ODE_FAMILIES[0]
    best_params = (2.0, 0.4, 1.5)
    best_score = float("inf")
    bounds = [(0.5, 5.0), (0.02, 1.2), (0.1, 3.5)]

    for fam in ODE_FAMILIES:
        def loss(p: list[float], _fam: str = fam) -> float:
            params = (p[0], p[1], p[2])
            total = 0.0
            for obs in obs_list:
                traj = ode_simulate(_fam, obs["x0"], obs["v0"], params, sample_times, dt=0.02)
                for (px, pv), s in zip(traj, obs["samples"]):
                    dx = px - s["x"]
                    dv = pv - s["v"]
                    total += dx * dx + dv * dv
            return total

        fit = _nelder_mead(loss, [2.5, 0.4, 1.5], [1.0, 0.25, 0.7], bounds, max_iter=220)
        sc = loss(fit)
        if sc < best_score:
            best_score = sc
            best_family = fam
            best_params = (fit[0], fit[1], fit[2])

    ood_preds = []
    for q in brief["ood_eval_queries"]:
        xf, vf = ode_simulate(best_family, q["x0"], q["v0"], best_params, [q["t"]])[0]
        ood_preds.append({"x": round(xf, 5), "v": round(vf, 5)})
    return {"family": best_family, "ood_predictions": ood_preds}


def solve_ode_naive(env: NonlinearOscillatorOodEnv) -> dict[str, Any]:
    """Naive fixed baseline (always guesses duffing_cubic and midpoint decay)."""
    brief = env.brief()
    env.act({"action": "launch", "x0": 0.5, "v0": 0.0})
    return {
        "family": "duffing_cubic",
        "ood_predictions": [{"x": 0.0, "v": 0.0} for _ in brief["ood_eval_queries"]],
    }


# ---------------------------------------------------------------------------
# Gymnasium / Prime Intellect `verifiers`-Style RLVR Wrapper & GRPO Metrics
# ---------------------------------------------------------------------------


class AltDataSampleRLVREnv:
    """Zero-dependency step/reset RLVR interface for public demo labs (`cstr` | `ode`).

    Returns `(obs, reward, done, info)` where `reward` is the canonical binary
    benchmark reward (`0.0` or `1.0`) and `info["dense_reward"]` provides a
    smooth `[0.0, 1.0]` partial-credit signal for GRPO anti-collapse training.
    """

    def __init__(self, lab: str, seed: int) -> None:
        if lab not in {"cstr", "ode"}:
            raise ValueError("lab must be 'cstr' or 'ode'")
        self.lab = lab
        self.seed = int(seed)
        self._env: CstrKineticsEnv | NonlinearOscillatorOodEnv | None = None
        self.done = False
        self.turns = 0

    def reset(self) -> dict[str, Any]:
        self._env = CstrKineticsEnv(self.seed) if self.lab == "cstr" else NonlinearOscillatorOodEnv(self.seed)
        self.done = False
        self.turns = 0
        return {"brief": self._env.brief(), "turns": 0}

    def state(self) -> dict[str, Any]:
        """Return read-only episode metadata (OpenEnv-style state inspection)."""
        return {
            "lab": self.lab,
            "lab_id": self._env.lab_id if self._env is not None else None,
            "seed": self.seed,
            "turns": self.turns,
            "done": self.done,
            "max_actions": self._env.max_actions if self._env is not None else None,
        }

    def step(self, action: dict[str, Any]) -> tuple[dict[str, Any], float, bool, dict[str, Any]]:
        if self._env is None:
            raise RuntimeError("Call reset() before step().")
        if self.done:
            raise RuntimeError("Episode finished; call reset() first.")
        self.turns += 1
        kind = str(action.get("action", "")).lower()
        if kind == "submit":
            grade = self._env.grade(action)
            self.done = True
            return (
                {"grade": grade, "turns": self.turns},
                float(grade["reward"]),
                True,
                {"turns": self.turns, **grade},
            )
        obs = self._env.act(action)
        return {"observation": obs, "turns": self.turns}, 0.0, False, {"turns": self.turns}


def grpo_group_stats(grades: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute GRPO group-collapse & reward-variance diagnostics across G rollouts."""
    n = len(grades)
    if n == 0:
        return {
            "group_size": 0,
            "pass_at_1": 0.0,
            "pass_at_k": 0.0,
            "binary_std": 0.0,
            "binary_group_collapsed": True,
            "dense_mean": 0.0,
            "dense_std": 0.0,
            "dense_group_collapsed": True,
        }
    bins = [1.0 if g.get("passed") else 0.0 for g in grades]
    denses = [float(g.get("dense_reward", 0.0)) for g in grades]
    b_mean = sum(bins) / n
    d_mean = sum(denses) / n
    b_std = math.sqrt(sum((v - b_mean) ** 2 for v in bins) / n)
    d_std = math.sqrt(sum((v - d_mean) ** 2 for v in denses) / n)
    return {
        "group_size": n,
        "pass_at_1": round(b_mean, 6),
        "pass_at_k": 1.0 if any(v > 0.0 for v in bins) else 0.0,
        "binary_std": round(b_std, 6),
        "binary_group_collapsed": b_std == 0.0,
        "dense_mean": round(d_mean, 6),
        "dense_std": round(d_std, 6),
        "dense_group_collapsed": d_std < 1e-9,
    }
