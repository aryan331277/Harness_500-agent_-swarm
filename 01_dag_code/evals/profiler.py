"""Runtime & receipt evaluation: critical path, agent profiling, overhead, concurrency, tradeoffs."""
from __future__ import annotations

import math
import statistics
from typing import Any

from harness.models.pricing import estimate_cost_usd
from harness.models.registry import ModelRegistry


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    rank = max(0, min(len(sorted_vals) - 1, math.ceil(len(sorted_vals) * pct) - 1))
    return float(sorted_vals[rank])


def _extract_intervals(trace: list[dict[str, Any]], node_results: dict[str, dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """Reconstruct (start_ms, end_ms) execution intervals per node from trace events."""
    starts: dict[str, float] = {}
    ends: dict[str, float] = {}
    for ev in trace or []:
        if not isinstance(ev, dict):
            continue
        nid = ev.get("node", "")
        kind = ev.get("event", "")
        t_ms = ev.get("t_ms")
        if not nid or nid == "team_lead" or t_ms is None:
            continue
        t_val = float(t_ms)
        if kind == "start":
            starts.setdefault(nid, t_val)
        elif kind in ("success", "failed", "timeout"):
            # executor appends a final 'success' event with finding only (no latency_ms);
            # prefer the scheduler event that carries latency_ms or the earliest end.
            if "latency_ms" in ev or nid not in ends:
                ends[nid] = t_val
                if nid not in starts and "latency_ms" in ev:
                    starts[nid] = max(0.0, t_val - float(ev["latency_ms"]))

    intervals: dict[str, tuple[float, float]] = {}
    for nid in set(starts) | set(ends) | set(node_results):
        lat = float(node_results.get(nid, {}).get("latency_ms", 0.0) or 0.0)
        if nid in starts and nid in ends:
            s, e = starts[nid], max(starts[nid], ends[nid])
        elif nid in ends:
            e = ends[nid]
            s = max(0.0, e - lat)
        elif nid in starts:
            s = starts[nid]
            e = s + lat
        else:
            continue
        intervals[nid] = (round(s, 2), round(e, 2))
    return intervals


def critical_path_analysis(
    nodes: list[str] | dict[str, Any],
    edges: list[tuple[str, str]],
    node_results: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute latency-weighted critical path, per-node slack, and bottleneck agent."""
    node_ids = list(nodes.keys()) if isinstance(nodes, dict) else list(nodes)
    if not node_ids:
        return {
            "critical_path_nodes": [],
            "critical_path_length": 0,
            "critical_path_ms": 0.0,
            "bottleneck_agent": None,
            "bottleneck_ms": 0.0,
            "bottleneck_share_pct": 0.0,
            "slack_ms": {},
        }

    preds: dict[str, list[str]] = {n: [] for n in node_ids}
    succs: dict[str, list[str]] = {n: [] for n in node_ids}
    for u, v in edges:
        if u in preds and v in preds and u != v:
            preds[v].append(u)
            succs[u].append(v)

    # Kahn topological order
    indeg = {n: len(preds[n]) for n in node_ids}
    queue = [n for n in node_ids if indeg[n] == 0]
    topo: list[str] = []
    while queue:
        cur = queue.pop(0)
        topo.append(cur)
        for nxt in succs[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if len(topo) < len(node_ids):
        topo = node_ids  # fallback if malformed

    dur = {n: float(node_results.get(n, {}).get("latency_ms", 0.0) or 0.0) for n in node_ids}

    # Forward pass: earliest start / finish
    es: dict[str, float] = {}
    ef: dict[str, float] = {}
    parent: dict[str, str | None] = {}
    for n in topo:
        if not preds[n]:
            es[n] = 0.0
            parent[n] = None
        else:
            best_p = max(preds[n], key=lambda p: ef.get(p, 0.0))
            es[n] = ef.get(best_p, 0.0)
            parent[n] = best_p
        ef[n] = es[n] + dur[n]

    makespan = max(ef.values(), default=0.0)
    end_node = max(topo, key=lambda n: ef[n]) if topo else None

    # Reconstruct critical path
    cp_nodes: list[str] = []
    cur = end_node
    seen: set[str] = set()
    while cur is not None and cur not in seen:
        seen.add(cur)
        cp_nodes.append(cur)
        cur = parent.get(cur)
    cp_nodes.reverse()

    # Backward pass: latest finish / start and slack
    lf: dict[str, float] = {}
    ls: dict[str, float] = {}
    for n in reversed(topo):
        if not succs[n]:
            lf[n] = makespan
        else:
            lf[n] = min(ls[s] for s in succs[n])
        ls[n] = lf[n] - dur[n]
    slack = {n: round(max(0.0, ls[n] - es[n]), 2) for n in node_ids}

    bottleneck = max(cp_nodes, key=lambda n: dur.get(n, 0.0)) if cp_nodes else None
    bottleneck_ms = round(dur.get(bottleneck, 0.0), 2) if bottleneck else 0.0
    bottleneck_share = round((bottleneck_ms / makespan * 100.0), 1) if makespan > 0 else 0.0

    return {
        "critical_path_nodes": cp_nodes,
        "critical_path_length": len(cp_nodes),
        "critical_path_ms": round(makespan, 2),
        "bottleneck_agent": bottleneck,
        "bottleneck_ms": bottleneck_ms,
        "bottleneck_share_pct": bottleneck_share,
        "slack_ms": slack,
    }


def agent_level_profiling(
    node_results: dict[str, dict[str, Any]],
    graph_nodes: dict[str, Any] | None = None,
    status: dict[str, str] | None = None,
    wall_ms: float = 0.0,
    registry: ModelRegistry | None = None,
) -> dict[str, Any]:
    """Profile per-agent latency, token usage, cost, and percentiles."""
    reg = registry or ModelRegistry()
    all_ids = list(graph_nodes.keys()) if graph_nodes else list(node_results.keys())
    total_node_ms = sum(float(node_results.get(nid, {}).get("latency_ms", 0.0) or 0.0) for nid in all_ids)
    agents: list[dict[str, Any]] = []
    exec_lats: list[float] = []

    for nid in all_ids:
        r = node_results.get(nid, {})
        st = (status or {}).get(nid) or ("SUCCESS" if nid in node_results else "PENDING")
        lat = float(r.get("latency_ms", 0.0) or 0.0)
        tin = int(r.get("tokens_in", 0) or 0)
        tout = int(r.get("tokens_out", 0) or 0)
        model = r.get("model") or (
            getattr(graph_nodes[nid], "model_assigned", None) if graph_nodes and nid in graph_nodes else None
        ) or "mock-medium"
        dept = getattr(graph_nodes[nid], "department", "") if graph_nodes and nid in graph_nodes else ""
        try:
            cost = estimate_cost_usd(reg, model, tin, tout)
        except Exception:
            cost = 0.0
        if st == "SUCCESS" or nid in node_results:
            exec_lats.append(lat)
        agents.append({
            "node_id": nid,
            "department": dept,
            "status": st,
            "model": model,
            "latency_ms": round(lat, 2),
            "share_of_total_time_pct": round((lat / total_node_ms * 100.0), 1) if total_node_ms > 0 else 0.0,
            "share_of_wall_time_pct": round((lat / wall_ms * 100.0), 1) if wall_ms > 0 else 0.0,
            "tokens_in": tin,
            "tokens_out": tout,
            "total_tokens": tin + tout,
            "cost_usd": round(cost, 6),
            "retries": int(r.get("retries", 0) or 0),
            "cache_hit": bool(r.get("cache_hit", False)),
        })

    agents.sort(key=lambda a: a["latency_ms"], reverse=True)
    sorted_lats = sorted(exec_lats)
    summary = {
        "count": len(exec_lats),
        "total_node_ms": round(total_node_ms, 2),
        "mean_ms": round(statistics.mean(sorted_lats), 2) if sorted_lats else 0.0,
        "min_ms": round(sorted_lats[0], 2) if sorted_lats else 0.0,
        "p50_ms": round(_percentile(sorted_lats, 0.50), 2),
        "p95_ms": round(_percentile(sorted_lats, 0.95), 2),
        "p99_ms": round(_percentile(sorted_lats, 0.99), 2),
        "max_ms": round(sorted_lats[-1], 2) if sorted_lats else 0.0,
    }
    return {
        "summary": summary,
        "top_agents": agents[:5],
        "agents": agents,
    }


def communication_overhead(
    edges: list[tuple[str, str]],
    trace: list[dict[str, Any]],
    node_results: dict[str, dict[str, Any]],
    wall_ms: float,
    critical_path_ms: float,
) -> dict[str, Any]:
    """Measure context-handoff delays, orchestration overhead, and context token volume."""
    intervals = _extract_intervals(trace, node_results)
    preds: dict[str, list[str]] = {}
    for u, v in edges:
        preds.setdefault(v, []).append(u)

    handoff_delays: list[dict[str, Any]] = []
    for nid, (start_ms, _) in intervals.items():
        deps = [p for p in preds.get(nid, []) if p in intervals]
        if not deps:
            continue
        ready_at = max(intervals[p][1] for p in deps)
        delay = max(0.0, start_ms - ready_at)
        handoff_delays.append({
            "node_id": nid,
            "ready_at_ms": round(ready_at, 2),
            "start_ms": round(start_ms, 2),
            "handoff_delay_ms": round(delay, 2),
        })

    delays = [h["handoff_delay_ms"] for h in handoff_delays]
    total_handoff = round(sum(delays), 2)
    orch_overhead = round(max(0.0, wall_ms - critical_path_ms), 2)
    context_tokens = sum(
        int(node_results.get(nid, {}).get("tokens_in", 0) or 0)
        for nid in preds
        if nid in node_results
    )
    return {
        "total_handoff_delay_ms": total_handoff,
        "mean_handoff_delay_ms": round(statistics.mean(delays), 2) if delays else 0.0,
        "max_handoff_delay_ms": round(max(delays), 2) if delays else 0.0,
        "orchestration_overhead_ms": orch_overhead,
        "overhead_pct": round((orch_overhead / wall_ms * 100.0), 1) if wall_ms > 0 else 0.0,
        "context_transfer_tokens": context_tokens,
        "edge_handoffs": sorted(handoff_delays, key=lambda h: h["handoff_delay_ms"], reverse=True)[:10],
    }


def concurrency_analysis(
    trace: list[dict[str, Any]],
    node_results: dict[str, dict[str, Any]],
    wall_ms: float,
    max_parallel: int = 4,
) -> dict[str, Any]:
    """Analyze actual runtime parallelism via sweep-line over execution intervals."""
    intervals = _extract_intervals(trace, node_results)
    points: list[tuple[float, int]] = []
    for s, e in intervals.values():
        if e <= s:
            e = s + 0.01
        points.append((s, 1))
        points.append((e, -1))
    # Process ends (-1) before starts (+1) at identical timestamps
    points.sort(key=lambda x: (x[0], x[1]))

    cur = 0
    peak = 0
    active_area = 0.0
    last_t = points[0][0] if points else 0.0
    for t, delta in points:
        if t > last_t and cur > 0:
            active_area += (t - last_t) * cur
        cur += delta
        if cur > peak:
            peak = cur
        last_t = t

    sum_node_ms = sum(float(r.get("latency_ms", 0.0) or 0.0) for r in node_results.values())
    eff_wall = wall_ms if wall_ms > 0 else (max((e for _, e in intervals.values()), default=0.0))
    mean_conc = round(active_area / eff_wall, 2) if eff_wall > 0 else 0.0
    speedup = round(sum_node_ms / eff_wall, 2) if eff_wall > 0 else 1.0
    util_pct = round((mean_conc / max(1, max_parallel)) * 100.0, 1)

    return {
        "max_parallel_configured": max_parallel,
        "peak_concurrency": peak,
        "mean_concurrency": mean_conc,
        "concurrency_utilization_pct": util_pct,
        "parallel_speedup": speedup,
        "is_parallel": peak > 1 and speedup > 1.15,
        "active_agent_intervals": len(intervals),
    }


def cost_latency_tradeoffs(scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify Pareto-optimal strategies and rank cost-latency-quality balance."""
    if not scenarios:
        return {"pareto_frontier": [], "ranked": [], "best_balance": None, "cheapest": None, "fastest": None}

    def _dominated(a: dict[str, Any], b: dict[str, Any]) -> bool:
        # b dominates a if b is <= cost, <= latency, >= quality, and strictly better on at least one
        le = (
            b["cost_usd"] <= a["cost_usd"]
            and b["total_time_ms"] <= a["total_time_ms"]
            and b["quality"] >= a["quality"]
        )
        strict = (
            b["cost_usd"] < a["cost_usd"]
            or b["total_time_ms"] < a["total_time_ms"]
            or b["quality"] > a["quality"]
        )
        return le and strict

    pareto = [
        s["name"]
        for s in scenarios
        if not any(_dominated(s, other) for other in scenarios if other is not s)
    ]

    max_cost = max((s["cost_usd"] for s in scenarios), default=1.0) or 1.0
    max_lat = max((s["total_time_ms"] for s in scenarios), default=1.0) or 1.0

    ranked = []
    for s in scenarios:
        norm_cost = s["cost_usd"] / max_cost
        norm_lat = s["total_time_ms"] / max_lat
        qual = s["quality"]
        # Balanced score: reward quality, penalize normalized cost + latency
        balance = round(qual - 0.35 * norm_cost - 0.35 * norm_lat, 4)
        q_per_dollar = round(qual / s["cost_usd"], 1) if s["cost_usd"] > 0 else float("inf")
        q_per_sec = round(qual / (s["total_time_ms"] / 1000.0), 3) if s["total_time_ms"] > 0 else 0.0
        ranked.append({
            "name": s["name"],
            "pareto_optimal": s["name"] in pareto,
            "balance_score": balance,
            "quality_per_dollar": q_per_dollar if math.isfinite(q_per_dollar) else None,
            "quality_per_sec": q_per_sec,
        })

    ranked.sort(key=lambda r: r["balance_score"], reverse=True)
    cheapest = min(scenarios, key=lambda s: s["cost_usd"])["name"]
    fastest = min(scenarios, key=lambda s: s["total_time_ms"])["name"]
    highest_quality = max(scenarios, key=lambda s: s["quality"])["name"]

    return {
        "pareto_frontier": pareto,
        "best_balance": ranked[0]["name"] if ranked else None,
        "cheapest": cheapest,
        "fastest": fastest,
        "highest_quality": highest_quality,
        "ranked": ranked,
    }


def evaluate_run(
    graph: Any,
    exec_result: dict[str, Any],
    trace: list[dict[str, Any]],
    max_parallel: int = 4,
    registry: ModelRegistry | None = None,
) -> dict[str, Any]:
    """Run all 4 single-run evaluation capabilities on a live/mock graph execution."""
    node_results = exec_result.get("results", {})
    wall_ms = float(exec_result.get("wall_ms", 0.0) or 0.0)
    edges = graph.edges()
    cp = critical_path_analysis(graph.nodes, edges, node_results)
    prof = agent_level_profiling(
        node_results,
        graph_nodes=graph.nodes,
        status=exec_result.get("status", {}),
        wall_ms=wall_ms,
        registry=registry,
    )
    comm = communication_overhead(edges, trace, node_results, wall_ms, cp["critical_path_ms"])
    conc = concurrency_analysis(trace, node_results, wall_ms, max_parallel=max_parallel)
    return {
        "critical_path": cp,
        "agent_profiling": prof,
        "communication_overhead": comm,
        "concurrency": conc,
    }


def evaluate_receipt(receipt: dict[str, Any], max_parallel: int = 4) -> dict[str, Any]:
    """Reconstruct and evaluate critical path, profiling, overhead, and concurrency from a saved receipt."""
    trace = receipt.get("trace", []) or []
    status = receipt.get("status", {}) or {}
    compute = receipt.get("compute", {}) or {}
    wall_ms = float(compute.get("latency_ms", 0.0) or 0.0)

    # Reconstruct per-node results from trace events
    node_results: dict[str, dict[str, Any]] = {}
    models: dict[str, str] = {}
    for ev in trace:
        if not isinstance(ev, dict):
            continue
        nid = ev.get("node", "")
        if not nid or nid == "team_lead":
            continue
        if ev.get("event") == "start" and "model" in ev:
            models[nid] = ev["model"]
        elif ev.get("event") in ("success", "failed", "timeout"):
            entry = node_results.setdefault(nid, {"model": models.get(nid, "mock-medium")})
            if "latency_ms" in ev:
                entry["latency_ms"] = float(ev["latency_ms"])
            if "tokens" in ev and isinstance(ev["tokens"], (list, tuple)) and len(ev["tokens"]) == 2:
                entry["tokens_in"] = int(ev["tokens"][0])
                entry["tokens_out"] = int(ev["tokens"][1])
            if ev.get("cached"):
                entry["cache_hit"] = True

    for nid in status:
        node_results.setdefault(nid, {"latency_ms": 0.0, "tokens_in": 0, "tokens_out": 0, "model": models.get(nid, "mock-medium")})

    # Reconstruct chain edges from receipt critical_path if explicit edges aren't stored
    cp_list = compute.get("critical_path", []) or []
    edges: list[tuple[str, str]] = [(cp_list[i], cp_list[i + 1]) for i in range(len(cp_list) - 1)]

    cp = critical_path_analysis(list(node_results.keys()), edges, node_results)
    prof = agent_level_profiling(node_results, status=status, wall_ms=wall_ms)
    comm = communication_overhead(edges, trace, node_results, wall_ms, cp["critical_path_ms"])
    conc = concurrency_analysis(trace, node_results, wall_ms, max_parallel=max_parallel)
    return {
        "critical_path": cp,
        "agent_profiling": prof,
        "communication_overhead": comm,
        "concurrency": conc,
    }
