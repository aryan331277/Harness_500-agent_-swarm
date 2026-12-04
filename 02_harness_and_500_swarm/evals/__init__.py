"""Execution evaluation, profiling, and counterfactual simulation."""
from __future__ import annotations

from .counterfactual import (
    DEFAULT_SCENARIOS,
    CounterfactualScenario,
    run_counterfactual_suite,
)
from .profiler import (
    agent_level_profiling,
    communication_overhead,
    concurrency_analysis,
    cost_latency_tradeoffs,
    critical_path_analysis,
    evaluate_receipt,
    evaluate_run,
)

__all__ = [
    "agent_level_profiling",
    "communication_overhead",
    "concurrency_analysis",
    "cost_latency_tradeoffs",
    "critical_path_analysis",
    "evaluate_receipt",
    "evaluate_run",
    "DEFAULT_SCENARIOS",
    "CounterfactualScenario",
    "run_counterfactual_suite",
]
