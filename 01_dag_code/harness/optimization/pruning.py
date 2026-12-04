from __future__ import annotations
from ..core.node import Node

def expected_value(node: Node, remaining_budget_usd: float = 1.0, avg_cost_usd: float = 0.01) -> dict:
    gain = (0.3 + 0.7 * node.estimated_difficulty) * node.intent_relevance
    # downstream importance approximated by verification flag + non-optional
    if not node.optional:
        gain = 1.0
    if node.verification_required:
        gain *= 1.1
    cost = max(1e-6, avg_cost_usd * (0.5 + node.estimated_difficulty))
    ev = gain / (cost * 100)  # scaled
    # budget pressure lowers EV threshold effect: if budget nearly gone, be stricter
    return {"gain": round(gain, 3), "cost": round(cost, 6), "ev": round(ev, 3)}

def decide(node: Node, threshold: float = 0.35, **kw) -> dict:
    if not node.optional:
        return {"decision": "EXECUTE", "reason": "required node"}
    ev = expected_value(node, **kw)
    if ev["ev"] < threshold:
        return {"decision": "SKIP", "reason": f"EV {ev['ev']} < {threshold}", **ev}
    return {"decision": "EXECUTE", "reason": f"EV {ev['ev']} >= {threshold}", **ev}
