from __future__ import annotations
from ..core.graph import AGHGraph
from ..models.registry import ModelRegistry
from .dag import optimize_dag
from .routing import route_node
from .pruning import decide

def optimize_graph(graph: AGHGraph, registry: ModelRegistry, alpha=1.0, beta=0.2, gamma=5.0,
                   quality_threshold=0.75, skip_threshold=0.35, use_real=False,
                   do_dag: bool = True, do_routing: bool = True, do_skip: bool = True) -> dict:
    dag_report = optimize_dag(graph) if do_dag else {"edges_before": len(graph.edges()),
                                                     "edges_after": len(graph.edges()),
                                                     "edges_removed": [], "skipped": "ablation no-dag",
                                                     "valid": True, "errors": []}
    routing, skipped = {}, []
    for nid, node in graph.nodes.items():
        if do_routing:
            r = route_node(node, registry, alpha, beta, gamma, quality_threshold, use_real)
        else:
            # ablation no-routing: single-tier baseline (medium / strong_real)
            from ..models.registry import ModelRegistry as _MR
            m = registry.resolve("strong_real" if use_real else "mock-medium")
            from .cost_model import estimate as _est
            e = _est(registry, m, node.task_type, node.estimated_difficulty)
            r = {"model": m, **e, "reason": "ablation no-routing: fixed tier"}
        node.model_assigned = r["model"]
        routing[nid] = r
        if not do_skip:
            continue
        d = decide(node, threshold=skip_threshold)
        if d["decision"] == "SKIP":
            skipped.append({"node": nid, **d})
    return {"dag": dag_report, "routing": routing, "skip_candidates": skipped}
