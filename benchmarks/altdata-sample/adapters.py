"""Interoperability adapters for 2026 RLVR & evaluation ecosystems.

Keeps core zero-dependency (Python 3.10+ stdlib only) while exposing clean,
standard entry points for:
1. Meta/Hugging Face OpenEnv (`OpenEnvAdapter`: typed `reset`/`step`/`state` + JSON dispatcher)
2. Prime Intellect `verifiers` (`load_environment`: dataset + rubric + GRPO group evaluation)
3. UK AISI `Inspect AI` (`build_inspect_samples` & lazy `altdata_inspect_task` factory)
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Sequence

try:
    from .envs import (
        PUBLIC_DEMO_SEEDS,
        AltDataSampleRLVREnv,
        CstrKineticsEnv,
        NonlinearOscillatorOodEnv,
        grpo_group_stats,
    )
    from .run_eval import SYSTEM_PROMPT, _extract_json_object
except ImportError:
    from envs import (
        PUBLIC_DEMO_SEEDS,
        AltDataSampleRLVREnv,
        CstrKineticsEnv,
        NonlinearOscillatorOodEnv,
        grpo_group_stats,
    )
    from run_eval import SYSTEM_PROMPT, _extract_json_object


# ---------------------------------------------------------------------------
# 1. OpenEnv-Style Typed Protocol (reset / step / state + JSON wire handler)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OpenEnvState:
    episode_id: str
    lab: str
    lab_id: str | None
    seed: int
    turns: int
    done: bool
    max_actions: int | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class OpenEnvStepResult:
    observation: dict[str, Any]
    reward: float
    done: bool
    info: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OpenEnvAdapter:
    """Typed reset/step/state adapter compatible with OpenEnv WebSocket/HTTP servers.

    Parameters
    ----------
    lab:
        ``"cstr"`` or ``"ode"``.
    seed:
        Deterministic procedural world seed (default public demo seeds ``1001..1005``).
    reward_mode:
        ``"binary"`` returns canonical ``0.0 | 1.0`` as ``result.reward`` while still
        exposing ``info["dense_reward"]``. ``"dense"`` returns smooth ``[0.0, 1.0]``
        shaping directly as ``result.reward`` for GRPO anti-collapse training.
    """

    def __init__(self, lab: str, seed: int = 1001, *, reward_mode: str = "binary") -> None:
        if reward_mode not in {"binary", "dense"}:
            raise ValueError("reward_mode must be 'binary' or 'dense'")
        self._env = AltDataSampleRLVREnv(lab, seed)
        self.reward_mode = reward_mode
        self._episode_seq = 0

    @property
    def episode_id(self) -> str:
        return f"{self._env.lab}-{self._env.seed}-ep{self._episode_seq}"

    def reset(self) -> OpenEnvStepResult:
        self._episode_seq += 1
        obs = self._env.reset()
        return OpenEnvStepResult(
            observation=obs,
            reward=0.0,
            done=False,
            info={"episode_id": self.episode_id, "state": self.state().to_dict()},
        )

    def state(self) -> OpenEnvState:
        raw = self._env.state()
        return OpenEnvState(
            episode_id=self.episode_id,
            lab=raw["lab"],
            lab_id=raw["lab_id"],
            seed=raw["seed"],
            turns=raw["turns"],
            done=raw["done"],
            max_actions=raw["max_actions"],
        )

    def step(self, action: dict[str, Any]) -> OpenEnvStepResult:
        obs, binary_reward, done, info = self._env.step(action)
        reward = float(info.get("dense_reward", binary_reward)) if (done and self.reward_mode == "dense") else float(binary_reward)
        enriched_info = {
            "episode_id": self.episode_id,
            "binary_reward": float(binary_reward),
            "dense_reward": float(info.get("dense_reward", 0.0)) if done else 0.0,
            **info,
        }
        return OpenEnvStepResult(observation=obs, reward=reward, done=done, info=enriched_info)

    def handle_message(self, payload: str | dict[str, Any]) -> dict[str, Any]:
        """Dispatch a JSON wire message (`{"op": "reset" | "step" | "state", ...}`)."""
        msg = json.loads(payload) if isinstance(payload, str) else payload
        if not isinstance(msg, dict):
            return {"error": "invalid_message", "message": "Expected a JSON object"}
        op = str(msg.get("op", "")).lower()
        if op == "reset":
            return {"ok": True, "op": "reset", "result": self.reset().to_dict()}
        if op == "state":
            return {"ok": True, "op": "state", "state": self.state().to_dict()}
        if op == "step":
            action = msg.get("action")
            if not isinstance(action, dict):
                return {"error": "invalid_action", "message": "step requires an object under 'action'"}
            return {"ok": True, "op": "step", "result": self.step(action).to_dict()}
        return {"error": "unsupported_op", "message": f"Unknown op '{op}'; expected reset, step, or state"}


# ---------------------------------------------------------------------------
# 2. Prime Intellect `verifiers`-Style Environment Loader (`load_environment`)
# ---------------------------------------------------------------------------


class AltDataVerifiersTaskset:
    """Self-contained taskset exposing Prime Intellect `verifiers` conventions.

    - `.dataset`: list of `{prompt, answer, info}` records ready for `vf-eval` / GRPO
    - `.create_env(lab, seed)`: creates a fresh `AltDataSampleRLVREnv`
    - `.reward_func(completion, info)`: deterministic verifier scoring both binary & dense rewards
    - `.evaluate_group(lab, seed, submissions)`: computes GRPO group-collapse diagnostics
    """

    def __init__(
        self,
        *,
        lab: str = "all",
        seeds: Sequence[int] = PUBLIC_DEMO_SEEDS,
        reward_mode: str = "dense",
    ) -> None:
        if lab not in {"all", "cstr", "ode"}:
            raise ValueError("lab must be 'all', 'cstr', or 'ode'")
        if reward_mode not in {"binary", "dense"}:
            raise ValueError("reward_mode must be 'binary' or 'dense'")
        self.lab = lab
        self.seeds = tuple(int(s) for s in seeds)
        self.reward_mode = reward_mode
        self.dataset: list[dict[str, Any]] = self._build_dataset()

    def _build_dataset(self) -> list[dict[str, Any]]:
        labs = ("cstr", "ode") if self.lab == "all" else (self.lab,)
        rows: list[dict[str, Any]] = []
        for lab_name in labs:
            for seed in self.seeds:
                env = CstrKineticsEnv(seed) if lab_name == "cstr" else NonlinearOscillatorOodEnv(seed)
                brief = env.brief()
                rows.append(
                    {
                        "id": f"{env.lab_id}:{seed}",
                        "prompt": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": f"Lab Brief:\n{json.dumps(brief, indent=2)}"},
                        ],
                        "answer": "",
                        "info": {
                            "lab": lab_name,
                            "lab_id": env.lab_id,
                            "seed": seed,
                            "max_actions": env.max_actions,
                        },
                    }
                )
        return rows

    def create_env(self, lab: str, seed: int) -> AltDataSampleRLVREnv:
        return AltDataSampleRLVREnv(lab, seed)

    def grade_submission(self, lab: str, seed: int, submission: dict[str, Any] | str) -> dict[str, Any]:
        env = CstrKineticsEnv(seed) if lab == "cstr" else NonlinearOscillatorOodEnv(seed)
        payload = _extract_json_object(submission) if isinstance(submission, str) else submission
        return env.grade(payload)

    def reward_func(self, completion: str | dict[str, Any], info: dict[str, Any]) -> float:
        try:
            grade = self.grade_submission(str(info["lab"]), int(info["seed"]), completion)
        except Exception:
            return 0.0
        return float(grade["dense_reward"]) if self.reward_mode == "dense" else float(grade["reward"])

    def evaluate_group(self, lab: str, seed: int, submissions: Sequence[dict[str, Any]]) -> dict[str, Any]:
        grades = [self.grade_submission(lab, seed, sub) for sub in submissions]
        return {"lab": lab, "seed": seed, "grades": grades, **grpo_group_stats(grades)}


def load_environment(
    lab: str = "all",
    seeds: Sequence[int] = PUBLIC_DEMO_SEEDS,
    reward_mode: str = "dense",
) -> AltDataVerifiersTaskset:
    """Standard `verifiers`-compatible entry point for Prime Intellect Hub / local GRPO."""
    return AltDataVerifiersTaskset(lab=lab, seeds=seeds, reward_mode=reward_mode)


# ---------------------------------------------------------------------------
# 3. UK AISI `Inspect AI` Dataset & Lazy `@task` Adapter
# ---------------------------------------------------------------------------


def build_inspect_samples(
    lab: str = "all",
    seeds: Sequence[int] = PUBLIC_DEMO_SEEDS,
) -> list[dict[str, Any]]:
    """Build deterministic Inspect-compatible sample dictionaries without requiring `inspect_ai`."""
    labs = ("cstr", "ode") if lab == "all" else (lab,)
    samples: list[dict[str, Any]] = []
    for lab_name in labs:
        for seed in seeds:
            env = CstrKineticsEnv(seed) if lab_name == "cstr" else NonlinearOscillatorOodEnv(seed)
            brief = env.brief()
            samples.append(
                {
                    "id": f"{env.lab_id}-{seed}",
                    "input": f"Lab Brief:\n{json.dumps(brief, indent=2)}",
                    "target": "pass",
                    "metadata": {
                        "lab": lab_name,
                        "lab_id": env.lab_id,
                        "seed": int(seed),
                        "max_actions": env.max_actions,
                    },
                }
            )
    return samples


def altdata_inspect_task(
    lab: str = "all",
    seeds: Sequence[int] = PUBLIC_DEMO_SEEDS,
) -> Any:
    """Create an `inspect_ai.Task` for interactive BatchIn-AltData evaluation.

    Requires optional dependency: ``pip install 'batchin-altdata-sample[inspect]'``
    (or ``pip install inspect-ai``).
    """
    try:
        from inspect_ai import Task
        from inspect_ai.dataset import MemoryDataset, Sample
        from inspect_ai.scorer import CORRECT, INCORRECT, Score, accuracy, scorer
        from inspect_ai.solver import TaskState, generate, system_message
    except ImportError as exc:
        raise ImportError(
            "inspect-ai is not installed. Install with: pip install inspect-ai"
        ) from exc

    raw_samples = build_inspect_samples(lab=lab, seeds=seeds)
    dataset = MemoryDataset(
        [
            Sample(
                id=s["id"],
                input=s["input"],
                target=s["target"],
                metadata=s["metadata"],
            )
            for s in raw_samples
        ]
    )

    @scorer(metrics=[accuracy()])
    def altdata_scorer():
        async def score(state: TaskState, target: Any) -> Score:
            meta = state.metadata
            env = (
                CstrKineticsEnv(int(meta["seed"]))
                if meta["lab"] == "cstr"
                else NonlinearOscillatorOodEnv(int(meta["seed"]))
            )
            try:
                sub = _extract_json_object(state.output.completion or "")
                grade = env.grade(sub)
            except Exception as exc:
                return Score(
                    value=INCORRECT,
                    explanation=f"Invalid JSON submission: {exc}",
                    metadata={"dense_reward": 0.0, "invalid_json": True},
                )
            return Score(
                value=CORRECT if grade["passed"] else INCORRECT,
                explanation=json.dumps(grade, sort_keys=True),
                metadata={
                    "dense_reward": float(grade.get("dense_reward", 0.0)),
                    "grade": grade,
                },
            )

        return score

    return Task(
        dataset=dataset,
        solver=[system_message(SYSTEM_PROMPT), generate()],
        scorer=altdata_scorer(),
        name=f"batchin-altdata-sample-{lab}",
    )
