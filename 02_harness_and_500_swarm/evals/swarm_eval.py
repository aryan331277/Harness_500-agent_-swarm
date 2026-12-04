"""Evaluate the 500-agent live swarm log (swarm_live.log) using AGH's 6-capability profiler."""
from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from typing import Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from evals.profiler import (
    agent_level_profiling,
    critical_path_analysis,
)


_AGENT_LINE = re.compile(
    r"^\[(\d{3})/500\]\s+\[([^\]]+)\]\s+([^\s|]+)\s+\|\s+([^|]+)\|\s+(\d+)\s+tok\s+\(([\d.]+)ms\)"
)


def evaluate_swarm_log(log_path: str = "swarm_live.log") -> dict[str, Any]:
    """Parse swarm_live.log and compute critical-path, agent profiling, overhead, and concurrency."""
    if not os.path.exists(log_path):
        raise FileNotFoundError(f"{log_path} not found")

    records: list[dict[str, Any]] = []
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = _AGENT_LINE.match(line.strip())
            if not m:
                continue
            idx, dept, agent_name, task_desc, tok, lat_ms = m.groups()
            records.append({
                "index": int(idx),
                "node_id": f"{int(idx):03d}_{agent_name}",
                "department": dept.strip(),
                "agent": agent_name.strip(),
                "task": task_desc.strip(),
                "tokens": int(tok),
                "latency_ms": float(lat_ms),
            })

    # Group by stage/department to construct departmental relay DAG
    by_dept: dict[str, list[dict[str, Any]]] = defaultdict(list)
    node_results: dict[str, dict[str, Any]] = {}
    status: dict[str, str] = {}
    for r in records:
        by_dept[r["department"]].append(r)
        node_results[r["node_id"]] = {
            "latency_ms": r["latency_ms"],
            "tokens_in": int(r["tokens"] * 0.4),
            "tokens_out": int(r["tokens"] * 0.6),
            "model": "openai/gpt-oss-120b" if "Lead" in r["department"] or "Head" in r["department"] else "openai/gpt-oss-20b",
        }
        status[r["node_id"]] = "SUCCESS"

    # Stage-level critical path: Team Lead -> Department Head -> Research Desk -> Data Desk -> Build Desk
    stage_order = ["Team Lead", "Department Head", "Research Desk", "Data Desk", "Build Desk"]
    edges: list[tuple[str, str]] = []
    prev_stage_nodes: list[str] = []
    for st in stage_order:
        cur_nodes = [r["node_id"] for r in by_dept.get(st, [])]
        if not cur_nodes:
            continue
        if prev_stage_nodes:
            # connect slowest of previous stage to all of current stage for stage-relay critical path
            anchor = max(prev_stage_nodes, key=lambda nid: node_results[nid]["latency_ms"])
            for c in cur_nodes:
                edges.append((anchor, c))
        prev_stage_nodes = cur_nodes

    cp = critical_path_analysis(list(node_results.keys()), edges, node_results)
    prof = agent_level_profiling(node_results, status=status, wall_ms=cp["critical_path_ms"])

    # Department breakdown
    dept_summary: dict[str, dict[str, Any]] = {}
    for dept, items in by_dept.items():
        lats = [x["latency_ms"] for x in items]
        toks = [x["tokens"] for x in items]
        dept_summary[dept] = {
            "agents_logged": len(items),
            "total_tokens": sum(toks),
            "sum_latency_ms": round(sum(lats), 1),
            "mean_latency_ms": round(sum(lats) / len(lats), 1),
            "fastest_agent": min(items, key=lambda x: x["latency_ms"])["node_id"],
            "slowest_agent": max(items, key=lambda x: x["latency_ms"])["node_id"],
        }

    # Concurrency estimate from 6 parallel workers (logged in swarm_live.log header)
    sum_node_ms = sum(r["latency_ms"] for r in records)
    configured_workers = 6
    est_wall_ms = round(sum_node_ms / configured_workers, 1)

    return {
        "log_path": log_path,
        "agents_logged": len(records),
        "total_tokens": sum(r["tokens"] for r in records),
        "sum_agent_latency_ms": round(sum_node_ms, 1),
        "configured_workers": configured_workers,
        "estimated_parallel_wall_ms": est_wall_ms,
        "critical_path": cp,
        "agent_profiling": {
            "summary": prof["summary"],
            "slowest_5": prof["agents"][:5],
            "fastest_5": list(reversed(prof["agents"][-5:])),
        },
        "departments": dept_summary,
    }


def main() -> None:
    rep = evaluate_swarm_log("swarm_live.log")
    out_path = os.path.join(os.path.dirname(__file__), "results", "swarm_500_eval.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=2)
    print(f"Saved 500-agent swarm eval -> {out_path}")
    print("Agents logged:", rep["agents_logged"], "| Total tokens:", rep["total_tokens"])
    print("Latency summary:", rep["agent_profiling"]["summary"])
    print("Slowest (worst latency):", rep["agent_profiling"]["slowest_5"][0]["node_id"], rep["agent_profiling"]["slowest_5"][0]["latency_ms"], "ms")
    print("Fastest (best latency):", rep["agent_profiling"]["fastest_5"][0]["node_id"], rep["agent_profiling"]["fastest_5"][0]["latency_ms"], "ms")
    print("Critical path bottleneck:", rep["critical_path"]["bottleneck_agent"], rep["critical_path"]["bottleneck_ms"], "ms")


if __name__ == "__main__":
    main()
