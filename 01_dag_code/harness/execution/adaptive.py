"""Runtime adaptive policy: CONTINUE / SKIP / EXPAND / REROUTE / VERIFY / TERMINATE.

Runs after each scheduler wave with live state. Every action records
{action, node, reason, tokens_saved_est} so receipts show what adapted and why.
"""
from __future__ import annotations

HIGH_CONF = 0.75  # matches routing quality_threshold: evidence this good needs no more digging
LOW_CONF = 0.45   # EXPAND/REROUTE when a required finding is weak


def _satisfiable_without_waiting(graph, node) -> bool:
    """True if node's requires are already covered by root/completed provides,
    i.e. waiting for its pending deps adds no information, only latency."""
    provided: set[str] = set()
    for nid, n in graph.nodes.items():
        if graph.dag.in_degree(nid) == 0:
            provided |= set(n.provides)
    for p in node.dependencies:
        if p in graph.nodes:
            provided |= set(graph.nodes[p].provides)
    provided |= {"overview"}
    return all(k in provided for k in (node.requires or []))


def decide_wave(graph, results: dict, status: dict) -> list[dict]:
    actions: list[dict] = []
    strong = [nid for nid, r in results.items()
              if isinstance(r, dict) and float(r.get("confidence", 0)) >= HIGH_CONF]
    for nid, node in graph.nodes.items():
        if nid in results:
            continue
        st = str(status.get(nid, "PENDING")).upper()
        if st not in ("PENDING", "READY"):
            continue
        # TERMINATE: low-intent optional node whose inputs are already satisfiable
        # while strong evidence is in hand -> waiting adds latency, not information.
        if getattr(node, "optional", False) and strong:
            if node.intent_relevance < 0.5 and _satisfiable_without_waiting(graph, node):
                trigger = max(strong, key=lambda s: float(results[s].get("confidence", 0)))
                actions.append({"action": "TERMINATE", "node": nid,
                                "reason": f"{trigger} conf {results[trigger].get('confidence')} high; "
                                          f"{nid} intent {node.intent_relevance}, inputs satisfiable",
                                "trigger": trigger})
    for nid, r in results.items():
        if nid not in graph.nodes:
            continue
        node = graph.nodes[nid]
        conf = float(r.get("confidence", 0.5)) if isinstance(r, dict) else 0.5
        # EXPAND: weak verified finding -> one more evidence pass (executor reruns, keeps best)
        if conf < LOW_CONF and getattr(node, "verification_required", False):
            actions.append({"action": "EXPAND", "node": nid,
                            "reason": f"conf {conf} < {LOW_CONF}; gather one more evidence pass",
                            "trigger": nid})
    return actions


def apply_actions(graph, status: dict, skips: dict, actions: list[dict],
                  results: dict) -> list[dict]:
    """Apply TERMINATE/SKIP immediately. EXPAND/REROUTE/VERIFY are directives
    the executor consumes (EXPAND = rerun keeping best; REROUTE handled on failure)."""
    applied = []
    for a in actions:
        nid = a.get("node")
        if not nid:
            applied.append(a)
            continue
        if a["action"] in ("TERMINATE", "SKIP"):
            if str(status.get(nid, "PENDING")).upper() in ("PENDING", "READY"):
                from ..core.state import NodeStatus
                status[nid] = NodeStatus.SKIPPED
                skips[nid] = f"adaptive-{a['action'].lower()}: {a['reason']}"
        applied.append(a)
    return applied


def generate_standup_report(graph, results: dict, status: dict) -> dict:
    """Span of Control: Roll up all swarm agents into a 5-department standup summary."""
    dept_stats: dict[str, dict] = {}
    for nid, node in graph.nodes.items():
        dept = getattr(node, "department", "") or "general"
        if dept not in dept_stats:
            dept_stats[dept] = {"total": 0, "success": 0, "running": 0, "pending": 0, "failed": 0, "bounced": 0}
        dept_stats[dept]["total"] += 1
        st = str(status.get(nid, "PENDING")).upper()
        if st == "SUCCESS":
            dept_stats[dept]["success"] += 1
        elif st in ("RUNNING", "READY"):
            dept_stats[dept]["running"] += 1
        elif st in ("FAILED", "TIMEOUT"):
            dept_stats[dept]["failed"] += 1
        else:
            dept_stats[dept]["pending"] += 1
        if getattr(node, "qa_critique", None):
            dept_stats[dept]["bounced"] += 1

    lines = []
    order = ["research", "data", "build", "qa", "editorial"]
    depts = [d for d in order if d in dept_stats] + [d for d in dept_stats if d not in order]
    for d in depts:
        s = dept_stats[d]
        pct = int((s["success"] / s["total"]) * 100) if s["total"] else 0
        b_info = f", {s['bounced']} bounced" if s["bounced"] else ""
        lines.append(f"{d:<9}: {s['success']}/{s['total']} done ({pct}%){b_info}")

    return {"lines": lines, "stats": dept_stats}
