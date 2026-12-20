"""BatchIn-AltData Public Sample (zero-dependency RLVR & physics eval package)."""

try:
    from .adapters import (
        AltDataVerifiersTaskset,
        OpenEnvAdapter,
        OpenEnvState,
        OpenEnvStepResult,
        altdata_inspect_task,
        build_inspect_samples,
        load_environment,
    )
    from .envs import (
        PUBLIC_DEMO_SEEDS,
        AltDataSampleRLVREnv,
        CstrKineticsEnv,
        NonlinearOscillatorOodEnv,
        grpo_group_stats,
    )
except ImportError:
    from adapters import (
        AltDataVerifiersTaskset,
        OpenEnvAdapter,
        OpenEnvState,
        OpenEnvStepResult,
        altdata_inspect_task,
        build_inspect_samples,
        load_environment,
    )
    from envs import (
        PUBLIC_DEMO_SEEDS,
        AltDataSampleRLVREnv,
        CstrKineticsEnv,
        NonlinearOscillatorOodEnv,
        grpo_group_stats,
    )

__version__ = "1.2.3"

__all__ = [
    "PUBLIC_DEMO_SEEDS",
    "AltDataSampleRLVREnv",
    "AltDataVerifiersTaskset",
    "CstrKineticsEnv",
    "NonlinearOscillatorOodEnv",
    "OpenEnvAdapter",
    "OpenEnvState",
    "OpenEnvStepResult",
    "altdata_inspect_task",
    "build_inspect_samples",
    "grpo_group_stats",
    "load_environment",
    "__version__",
]
