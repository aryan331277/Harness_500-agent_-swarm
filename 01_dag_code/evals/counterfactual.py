"""Counterfactual optimization & simulation across alternative execution graphs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harness.core.graph import AGHGraph
from harness.execution.executor import run_end_to_end
from harness.models.client import make_client
from harness.models.registry import ModelRegistry
from harness.observability.metrics import aggregate
from harness.observability.tracer import Tracer
from harness.optimization.optimizer import optimize_graph
from harness.planning.planner import build_graph
from .profiler import cost_latency_tradeoffs, evaluate_run


@dataclass(frozen=True)
class CounterfactualScenario:
    name: str
    label: str
    strategy: str = "optimized"
    decomposition: str = "naive"
    max_parallel: int = 4
    skip_threshold: float = 0.35
    alpha: float = 1.0
    beta: float = 0.2
    gamma: float = 5.0
    quality_threshold: float = 0.75
    max_optional_keep: int | None = None


DEFAULT_SCENARIOS: list[CounterfactualScenario] = [
    CounterfactualScenario(
        name="sequential",
        label="Sequential execution",
        strategy="sequential",
        max_parallel=1,
    ),
    CounterfactualScenario(
        name="original",
        label="Original Harness execution",
        strategy="optimized",
        max_parallel=4,
    ),
    CounterfactualScenario(
        name="increased_parallelism",
        label="Increased parallelism",
        strategy="optimized",
        max_parallel=16,
    ),
    CounterfactualScenario(
        name="reduced_agents",
        label="Reduced agent count",
        strategy="optimized",
        max_parallel=4,
        skip_threshold=0.95,
        max_optional_keep=1,
    ),
    CounterfactualScenario(
        name="alt_routing",
        label="Alternative model routing",
        strategy="optimized",
        max_parallel=4,
        alpha=5.0,
        beta=0.1,
        gamma=1.0,
        quality_threshold=0.6,
    ),
    CounterfactualScenario(
        name="alt_decomposition",
        label="Different task decomposition",
        strategy="optimized",
        decomposition="hand",
        max_parallel=4,
    ),
]


def _to_sequential_chain(g: AGHGraph, reg: ModelRegistry, mock: bool) -> AGHGraph:
    g2 = AGHGraph()
    prev = None
    model = reg.resolve("mock-medium" if mock else "strong_real")
    for nid in list(g.nodes.keys()):
        n = g.nodes[nid].model_copy()
        n.dependencies = [prev] if prev else []
        n.model_assigned = model
        g2.add_node(n)
        prev = nid
    return g2


async def _run_one_scenario(
    task: str,
    scenario: CounterfactualScenario,
    mock: bool,
    api_key: str,
) -> dict[str, Any]:
    reg = ModelRegistry()
    client = make_client(use_mock=mock, api_key=api_key)
    use_real = not mock
    g = build_graph(task, mode=scenario.decomposition)

    skip_nodes: set[str] = set()
    if scenario.strategy == "sequential":
        g = _to_sequential_chain(g, reg, mock)
    else:
        opt_rep = optimize_graph(
            g,
            reg,
            alpha=scenario.alpha,
            beta=scenario.beta,
            gamma=scenario.gamma,
            quality_threshold=scenario.quality_threshold,
            skip_threshold=scenario.skip_threshold,
            use_real=use_real,
        )
        skip_nodes = {s["node"] for s in opt_rep.get("skip_candidates", [])}
        if scenario.max_optional_keep is not None:
            opt_nodes = [nid for nid, n in g.nodes.items() if n.optional and nid not in skip_nodes]
            for nid in opt_nodes[scenario.max_optional_keep :]:
                skip_nodes.add(nid)

    tracer = Tracer(f"cf-{scenario.name}")
    synth_model = reg.resolve("mock-strong" if mock else "strong_real")
    res = await run_end_to_end(
        g,
        client,
        tracer,
        skip_nodes=skip_nodes,
        synth_model=synth_model,
        max_parallel=scenario.max_parallel,
        cache=None,  # cache-isolated for fair counterfactual comparison
        adaptive=False,
        registry=reg,
    )
    m = aggregate(g, res, reg, synth_tokens=res.get("synth_tokens", (0, 0)), synth_model=synth_model)
    trace_list = tracer.to_list()
    eval_rep = evaluate_run(g, res, trace_list, max_parallel=scenario.max_parallel, registry=reg)

    # Compute content-grounded quality score
    from benchmarks.evaluation.score import evidence_score

    fake_receipt = {
        "synthesis": res.get("synthesis", ""),
        "trace": trace_list,
        "status": res["status"],
        "reliability": {"verification": res.get("verification", {})},
        "compute": {"total_tokens": m["total_tokens"]},
    }
    q_rep = evidence_score(fake_receipt)
    quality = float(q_rep.get("quality", 0.0) or 0.0)

    prof_sum = eval_rep["agent_profiling"]["summary"]
    cp = eval_rep["critical_path"]
    comm = eval_rep["communication_overhead"]
    conc = eval_rep["concurrency"]
    exec_cnt = m["nodes_executed"]
    cost_usd = float(m["cost_usd"])
    cost_per_success = round(cost_usd / max(1, exec_cnt), 6) if exec_cnt > 0 else cost_usd

    return {
        "name": scenario.name,
        "label": scenario.label,
        "nodes_planned": m["nodes_planned"],
        "nodes_executed": exec_cnt,
        "nodes_skipped": m["nodes_skipped"],
        "p50_ms": prof_sum["p50_ms"],
        "p95_ms": prof_sum["p95_ms"],
        "p99_ms": prof_sum["p99_ms"],
        "total_time_ms": round(float(m["latency_ms"]), 2),
        "total_tokens": int(m["total_tokens"]),
        "cost_usd": cost_usd,
        "cost_per_success_usd": cost_per_success,
        "quality": round(quality, 3),
        "critical_path_length": cp["critical_path_length"],
        "critical_path_ms": cp["critical_path_ms"],
        "bottleneck_agent": cp["bottleneck_agent"],
        "handoff_delay_ms": comm["total_handoff_delay_ms"],
        "orchestration_overhead_ms": comm["orchestration_overhead_ms"],
        "peak_concurrency": conc["peak_concurrency"],
        "parallel_speedup": conc["parallel_speedup"],
    }


async def run_counterfactual_suite(
    task: str = "Compare vLLM, SGLang and TensorRT-LLM for LLM inference",
    mock: bool = True,
    api_key: str = "",
    scenarios: list[CounterfactualScenario] | None = None,
) -> dict[str, Any]:
    """Run the counterfactual comparison suite across execution configurations."""
    scens = scenarios or DEFAULT_SCENARIOS
    rows: list[dict[str, Any]] = []
    for s in scens:
        row = await _run_one_scenario(task, s, mock=mock, api_key=api_key)
        rows.append(row)

    # Quality retention relative to original harness execution (or first row if absent)
    base = next((r for r in rows if r["name"] == "original"), rows[0] if rows else None)
    base_q = base["quality"] if base and base["quality"] > 0 else 1.0
    for r in rows:
        r["quality_retention"] = round(r["quality"] / base_q, 3)

    tradeoffs = cost_latency_tradeoffs(rows)
    return {
        "task": task,
        "mock": mock,
        "scenarios": rows,
        "tradeoffs": tradeoffs,
    }
