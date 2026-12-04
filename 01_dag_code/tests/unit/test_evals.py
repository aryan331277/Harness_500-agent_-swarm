"""Unit & integration tests for the 6 evaluation capabilities and counterfactual simulation."""
from __future__ import annotations

import asyncio
import pytest

from evals import (
    agent_level_profiling,
    communication_overhead,
    concurrency_analysis,
    cost_latency_tradeoffs,
    critical_path_analysis,
    evaluate_receipt,
    run_counterfactual_suite,
)


def test_critical_path_analysis_weighted_and_slack():
    nodes = ["root", "fast_branch", "slow_branch", "sink"]
    edges = [("root", "fast_branch"), ("root", "slow_branch"), ("fast_branch", "sink"), ("slow_branch", "sink")]
    results = {
        "root": {"latency_ms": 100.0},
        "fast_branch": {"latency_ms": 50.0},
        "slow_branch": {"latency_ms": 400.0},
        "sink": {"latency_ms": 80.0},
    }
    rep = critical_path_analysis(nodes, edges, results)
    assert rep["critical_path_nodes"] == ["root", "slow_branch", "sink"]
    assert rep["critical_path_length"] == 3
    assert rep["critical_path_ms"] == 580.0
    assert rep["bottleneck_agent"] == "slow_branch"
    assert rep["bottleneck_ms"] == 400.0
    assert rep["slack_ms"]["fast_branch"] == 350.0
    assert rep["slack_ms"]["slow_branch"] == 0.0


def test_agent_level_profiling_percentiles_and_ranking():
    results = {
        "a": {"latency_ms": 100.0, "tokens_in": 100, "tokens_out": 50, "model": "mock-cheap"},
        "b": {"latency_ms": 500.0, "tokens_in": 300, "tokens_out": 200, "model": "mock-strong"},
        "c": {"latency_ms": 200.0, "tokens_in": 150, "tokens_out": 80, "model": "mock-medium"},
    }
    rep = agent_level_profiling(results, wall_ms=600.0)
    assert rep["top_agents"][0]["node_id"] == "b"
    assert rep["summary"]["count"] == 3
    assert rep["summary"]["p50_ms"] == 200.0
    assert rep["summary"]["max_ms"] == 500.0
    assert rep["summary"]["total_node_ms"] == 800.0


def test_communication_overhead_and_concurrency_parallel():
    edges = [("root", "w1"), ("root", "w2")]
    trace = [
        {"t_ms": 0.0, "node": "root", "event": "start"},
        {"t_ms": 100.0, "node": "root", "event": "success", "latency_ms": 100.0},
        {"t_ms": 120.0, "node": "w1", "event": "start"},
        {"t_ms": 125.0, "node": "w2", "event": "start"},
        {"t_ms": 320.0, "node": "w1", "event": "success", "latency_ms": 200.0},
        {"t_ms": 325.0, "node": "w2", "event": "success", "latency_ms": 200.0},
    ]
    results = {
        "root": {"latency_ms": 100.0, "tokens_in": 50, "tokens_out": 50},
        "w1": {"latency_ms": 200.0, "tokens_in": 120, "tokens_out": 60},
        "w2": {"latency_ms": 200.0, "tokens_in": 130, "tokens_out": 60},
    }
    comm = communication_overhead(edges, trace, results, wall_ms=350.0, critical_path_ms=300.0)
    assert comm["total_handoff_delay_ms"] == 45.0  # (120-100) + (125-100)
    assert comm["orchestration_overhead_ms"] == 50.0
    assert comm["context_transfer_tokens"] == 250  # w1 + w2

    conc = concurrency_analysis(trace, results, wall_ms=350.0, max_parallel=4)
    assert conc["peak_concurrency"] == 2
    assert conc["is_parallel"] is True
    assert conc["parallel_speedup"] > 1.3


def test_cost_latency_tradeoffs_pareto():
    scenarios = [
        {"name": "cheap_fast", "cost_usd": 0.001, "total_time_ms": 200.0, "quality": 0.8},
        {"name": "expensive_slow_worse", "cost_usd": 0.010, "total_time_ms": 1000.0, "quality": 0.7},
        {"name": "high_qual", "cost_usd": 0.005, "total_time_ms": 400.0, "quality": 0.95},
    ]
    tr = cost_latency_tradeoffs(scenarios)
    assert "cheap_fast" in tr["pareto_frontier"]
    assert "high_qual" in tr["pareto_frontier"]
    assert "expensive_slow_worse" not in tr["pareto_frontier"]
    assert tr["cheapest"] == "cheap_fast"
    assert tr["fastest"] == "cheap_fast"
    assert tr["highest_quality"] == "high_qual"


def test_evaluate_receipt_roundtrip():
    receipt = {
        "compute": {"latency_ms": 250.0, "critical_path": ["n1", "n2"]},
        "status": {"n1": "SUCCESS", "n2": "SUCCESS"},
        "trace": [
            {"t_ms": 0.0, "node": "n1", "event": "start", "model": "mock-cheap"},
            {"t_ms": 100.0, "node": "n1", "event": "success", "latency_ms": 100.0, "tokens": [50, 40]},
            {"t_ms": 110.0, "node": "n2", "event": "start", "model": "mock-strong"},
            {"t_ms": 230.0, "node": "n2", "event": "success", "latency_ms": 120.0, "tokens": [100, 80]},
        ],
    }
    rep = evaluate_receipt(receipt)
    assert rep["critical_path"]["critical_path_ms"] == 220.0
    assert rep["critical_path"]["bottleneck_agent"] == "n2"
    assert rep["communication_overhead"]["total_handoff_delay_ms"] == 10.0
    assert rep["concurrency"]["peak_concurrency"] == 1


def test_counterfactual_suite_all_six_scenarios():
    rep = asyncio.run(run_counterfactual_suite(task="Compare vLLM and SGLang", mock=True))
    names = [s["name"] for s in rep["scenarios"]]
    assert names == [
        "sequential",
        "original",
        "increased_parallelism",
        "reduced_agents",
        "alt_routing",
        "alt_decomposition",
    ]
    for s in rep["scenarios"]:
        for key in (
            "p50_ms",
            "p95_ms",
            "p99_ms",
            "total_time_ms",
            "total_tokens",
            "cost_per_success_usd",
            "quality_retention",
            "critical_path_length",
            "critical_path_ms",
        ):
            assert key in s
    assert rep["tradeoffs"]["pareto_frontier"]
    assert rep["tradeoffs"]["best_balance"] in names
