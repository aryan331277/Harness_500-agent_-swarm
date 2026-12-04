from __future__ import annotations
from ..core.node import Node
from ..models.registry import ModelRegistry
from .cost_model import estimate

CANDIDATES = ["cheap", "medium", "strong"]

def route_node(node: Node, registry: ModelRegistry, alpha=1.0, beta=0.2, gamma=5.0, quality_threshold=0.75, use_real=False) -> dict:
    cands = ["cheap_real", "strong_real"] if use_real else CANDIDATES
    if node.model_policy != "auto":
        policy = node.model_policy
        # map abstract tier names to real/mock equivalents when use_real is set
        if use_real:
            _tier_map = {"cheap": "cheap_real", "medium": "strong_real", "strong": "strong_real",
                         "swarm": "cheap_real", "lead": "strong_real"}
            policy = _tier_map.get(policy, policy)
        else:
            _tier_map = {"cheap_real": "cheap", "strong_real": "strong",
                         "swarm": "cheap", "lead": "strong",
                         "swarm_mock": "cheap", "lead_mock": "strong"}
            policy = _tier_map.get(policy, policy)
        m = registry.resolve(policy)
        e = estimate(registry, m, node.task_type, node.estimated_difficulty)
        return {"model": m, **e, "reason": f"pinned policy ({node.model_policy} -> {policy})"}
    best, best_score = None, float("inf")
    scored = []
    for c in cands:
        m = registry.resolve(c)
        e = estimate(registry, m, node.task_type, node.estimated_difficulty)
        qloss = max(0.0, 1.0 - e["quality"])
        # normalize: cost in cents-ish, latency in seconds
        score = alpha * (e["cost_usd"] * 1000) + beta * (e["latency_ms"] / 1000) + gamma * qloss
        feasible = e["quality"] >= quality_threshold or c == cands[-1]
        scored.append((score, m, e, feasible))
    scored.sort(key=lambda x: x[0])
    for score, m, e, feasible in scored:
        if feasible:
            best = (m, e, score)
            break
    if best is None:
        score, m, e, _ = scored[-1]
        best = (m, e, score)
    m, e, score = best
    return {"model": m, "quality": e["quality"], "cost_usd": e["cost_usd"],
            "latency_ms": e["latency_ms"], "score": round(score, 4),
            "reason": f"min alpha*cost+beta*lat+gamma*qloss (thr={quality_threshold})"}
