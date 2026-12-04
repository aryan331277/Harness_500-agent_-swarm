from __future__ import annotations
import statistics
from ..models.registry import ModelRegistry
from ..models.pricing import estimate_cost_usd

def aggregate(graph, sched: dict, registry: ModelRegistry, synth_tokens=(0, 0), synth_model="mock-strong") -> dict:
    tin = sum(r.get("tokens_in", 0) for r in sched["results"].values())
    tout = sum(r.get("tokens_out", 0) for r in sched["results"].values())
    tin += synth_tokens[0]; tout += synth_tokens[1]
    lats = [r.get("latency_ms", 0) for r in sched["results"].values() if "latency_ms" in r]
    cost = 0.0
    for nid, r in sched["results"].items():
        m = graph.nodes[nid].model_assigned or "mock-medium" if nid in graph.nodes else "mock-medium"
        cost += estimate_cost_usd(registry, m, r.get("tokens_in", 0), r.get("tokens_out", 0))
    cost += estimate_cost_usd(registry, synth_model, synth_tokens[0], synth_tokens[1])
    cp = graph.critical_path()
    return {
        "input_tokens": tin, "output_tokens": tout, "total_tokens": tin + tout,
        "cost_usd": round(cost, 6),
        "latency_ms": sched.get("wall_ms", 0),
        "latency_mean_ms": round(statistics.mean(lats), 1) if lats else 0,
        "latency_p95_ms": round(sorted(lats)[max(0, int(len(lats) * 0.95) - 1)], 1) if lats else 0,
        "critical_path": cp,
        "retries": sum(sched.get("retries", {}).values()),
        "nodes_planned": len(graph.nodes),
        "nodes_executed": sum(1 for s in sched["status"].values() if s == "SUCCESS"),
        "nodes_skipped": sum(1 for s in sched["status"].values() if s == "SKIPPED"),
        "nodes_failed": sum(1 for s in sched["status"].values() if s in ("FAILED", "TIMEOUT", "BLOCKED")),
    }
