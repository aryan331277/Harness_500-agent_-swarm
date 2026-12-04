from __future__ import annotations
import asyncio, time
from ..core.graph import AGHGraph
from ..core.state import NodeStatus
from ..models.client import LLMClient
from .worker import run_node

try:
    from ..models.pricing import estimate_cost_usd
except Exception:
    estimate_cost_usd = None


async def execute_graph(graph: AGHGraph, client: LLMClient, tracer=None, max_parallel: int = 4,
                        skip_nodes: set[str] | None = None, timeout_default: int = 120,
                        cache=None, budget: dict | None = None, adaptive: bool = False,
                        registry=None) -> dict:
    skip_nodes = skip_nodes or set()
    status = {nid: NodeStatus.PENDING for nid in graph.nodes}
    results: dict[str, dict] = {}
    skips: dict[str, str] = {nid: "pre-pruned by optimizer" for nid in skip_nodes if nid in graph.nodes}
    for nid in skips:
        status[nid] = NodeStatus.SKIPPED
    sem = asyncio.Semaphore(max_parallel)
    retries: dict[str, int] = {nid: 0 for nid in graph.nodes}
    adaptive_actions: list[dict] = []
    # adaptive wave-0 gate: low-intent optional nodes are runtime-SKIPs (same EV
    # rule as static pre-prune, but decided by the runtime scheduler and recorded
    # as adaptive actions). Deeper TERMINATE/EXPAND decisions follow per wave.
    if adaptive:
        try:
            from ..optimization.pruning import decide as _ev_decide
            for nid, node in graph.nodes.items():
                if node.optional and node.intent_relevance < 0.5 \
                        and status[nid] == NodeStatus.PENDING:
                    d = _ev_decide(node)
                    if d.get("decision") == "SKIP":
                        status[nid] = NodeStatus.SKIPPED
                        skips[nid] = (f"adaptive-skip: EV {d.get('ev')} < threshold; "
                                      f"intent {node.intent_relevance}")
                        adaptive_actions.append({"action": "SKIP", "node": nid,
                                                 "reason": skips[nid], "trigger": "wave-0"})
        except Exception:
            pass
    cache_hits = 0
    spent_tokens = 0
    spent_cost = 0.0
    rerouted: set[str] = set()
    loop_start = time.time()

    def budget_exceeded() -> str | None:
        if not budget:
            return None
        if budget.get("max_tokens") and spent_tokens >= budget["max_tokens"]:
            return f"token budget {spent_tokens}>={budget['max_tokens']}"
        if budget.get("max_cost_usd") is not None and spent_cost >= budget["max_cost_usd"]:
            return f"cost budget {spent_cost:.4f}>={budget['max_cost_usd']}"
        return None

    def deps_met(nid: str) -> tuple[bool, bool]:
        node = graph.nodes[nid]
        deps = list(dict.fromkeys(node.dependencies + list(graph.dag.predecessors(nid))))
        if not deps:
            return True, False
        successes = sum(1 for d in deps if status.get(d) in (NodeStatus.SUCCESS, NodeStatus.SKIPPED))
        failures = sum(1 for d in deps if status.get(d) in (NodeStatus.FAILED, NodeStatus.BLOCKED, NodeStatus.TIMEOUT))
        if successes + failures < len(deps):
            return False, False
        if successes > 0:
            return True, False
        return False, True

    async def run_one(nid: str):
        nonlocal cache_hits, spent_tokens, spent_cost
        node = graph.nodes[nid]
        async with sem:
            # budget gate: skip optional work when budget is gone
            over = budget_exceeded()
            if over and node.optional and status[nid] == NodeStatus.READY:
                status[nid] = NodeStatus.SKIPPED
                skips[nid] = f"budget-exceeded: {over}"
                return
            status[nid] = NodeStatus.RUNNING
            t0 = time.time()
            if tracer:
                tracer.event(nid, "start", model=node.model_assigned or "mock-medium")
            dep_outs = {d: results[d].get("finding", "") for d in node.dependencies if d in results}
            # cache lookup (exact key)
            ckey = None
            if cache is not None:
                try:
                    ckey = cache.key(nid, dep_outs, node.model_assigned or "mock-medium")
                    hit = cache.get(ckey)
                except Exception:
                    hit = None
                if hit and isinstance(hit, dict) and "finding" in hit:
                    out = dict(hit)
                    out["cache_hit"] = True
                    out["latency_ms"] = 0.0
                    out["retries"] = 0
                    results[nid] = out
                    status[nid] = NodeStatus.SUCCESS
                    cache_hits += 1
                    if tracer:
                        tracer.event(nid, "success", latency_ms=0.0, cached=True,
                                     tokens=(out.get("tokens_in", 0), out.get("tokens_out", 0)))
                    return
            attempt = 0
            is_real = type(client).__name__ != "MockClient"
            is_lead = getattr(node, "model_policy", "") == "lead"
            effective_model = node.model_assigned or (("openai/gpt-oss-120b" if is_lead else "openai/gpt-oss-20b") if is_real else ("mock-strong" if is_lead else "mock-medium"))
            while True:
                try:
                    out = await asyncio.wait_for(
                        run_node(node, dep_outs, client, effective_model),
                        timeout=node.timeout or timeout_default)
                    out["latency_ms"] = round((time.time() - t0) * 1000, 1)
                    out["retries"] = attempt
                    results[nid] = out
                    status[nid] = NodeStatus.SUCCESS
                    done_so_far = sum(1 for s in status.values() if s == NodeStatus.SUCCESS)
                    dept_str = f"({node.department})" if getattr(node, "department", "") else ""
                    print(f"[{done_so_far}/{len(graph.nodes)}] [OK] Agent {nid} finished {dept_str} in {out['latency_ms']}ms", flush=True)
                    spent_tokens += out.get("tokens_in", 0) + out.get("tokens_out", 0)
                    if estimate_cost_usd and registry is not None:
                        try:
                            spent_cost += estimate_cost_usd(
                                registry, node.model_assigned or "mock-medium",
                                out.get("tokens_in", 0), out.get("tokens_out", 0))
                        except Exception:
                            pass
                    if cache is not None and ckey:
                        try:
                            cache.put(ckey, {k: out[k] for k in
                                             ("finding", "evidence", "confidence", "tokens_in",
                                              "tokens_out", "model") if k in out})
                        except Exception:
                            pass
                    if tracer:
                        tracer.event(nid, "success", latency_ms=out["latency_ms"],
                                     tokens=(out["tokens_in"], out["tokens_out"]),
                                     confidence=out.get("confidence"))
                    return
                except asyncio.TimeoutError:
                    if attempt < node.max_retries:
                        attempt += 1
                        retries[nid] = attempt
                        continue
                    # REROUTE once to strong model on timeout (adaptive directive)
                    if adaptive and nid not in rerouted and registry is not None:
                        try:
                            node.model_assigned = registry.resolve("strong_real" if type(client).__name__ != "MockClient" else "mock-strong")
                        except Exception:
                            pass
                        rerouted.add(nid)
                        adaptive_actions.append({"action": "REROUTE", "node": nid,
                                                 "reason": "timeout; rerouted to strong model",
                                                 "trigger": nid})
                        attempt += 1
                        retries[nid] = attempt
                        continue
                    status[nid] = NodeStatus.TIMEOUT
                    results[nid] = {"node_id": nid, "error": "timeout", "retries": attempt}
                    if tracer:
                        tracer.event(nid, "timeout")
                    return
                except Exception as e:
                    if attempt < node.max_retries:
                        attempt += 1
                        retries[nid] = attempt
                        continue
                    status[nid] = NodeStatus.FAILED
                    results[nid] = {"node_id": nid, "error": str(e)[:300], "retries": attempt}
                    if tracer:
                        tracer.event(nid, "failed", error=str(e)[:200])
                    return

    standups: list[dict] = []
    bounced_claims: list[dict] = []

    # main ready-queue loop (wave-based so adaptive policy sees intermediate state)
    while True:
        for nid, s in list(status.items()):
            if s == NodeStatus.PENDING:
                ready, blocked = deps_met(nid)
                if blocked:
                    status[nid] = NodeStatus.BLOCKED
        ready = [nid for nid, s in status.items() if s == NodeStatus.PENDING and deps_met(nid)[0]]
        if not ready:
            if all(s not in (NodeStatus.PENDING, NodeStatus.READY, NodeStatus.RUNNING) for s in status.values()):
                break
            await asyncio.sleep(0.02)
            if not any(s == NodeStatus.RUNNING for s in status.values()):
                pend = [n for n, s in status.items() if s == NodeStatus.PENDING]
                if pend:
                    for n in pend:
                        status[n] = NodeStatus.BLOCKED
                    break
            continue
        for nid in ready:
            status[nid] = NodeStatus.READY
        await asyncio.gather(*(run_one(nid) for nid in ready))

        # Standup checkpoint (Span of Control: Grok/Team Lead reads 5 department lines)
        try:
            from .adaptive import generate_standup_report
            standup = generate_standup_report(graph, results, {k: v.value for k, v in status.items()})
            standups.append(standup)
            if tracer:
                tracer.event("team_lead", "standup", lines=standup["lines"])
        except Exception:
            pass

        # QA Bounce-back hook: failed claim -> back to its owner, never patched downstream
        for qid in ready:
            qnode = graph.nodes.get(qid)
            if qnode and (getattr(qnode, "department", "") == "qa" or qnode.task_type == "verification"):
                q_res = results.get(qid, {})
                q_finding = str(q_res.get("finding", "")).upper()
                if "BOUNCE" in q_finding or "FAIL" in q_finding or "REJECT" in q_finding:
                    for dep in qnode.dependencies:
                        if dep in graph.nodes and retries.get(dep, 0) < graph.nodes[dep].max_retries:
                            dep_node = graph.nodes[dep]
                            retries[dep] = retries.get(dep, 0) + 1
                            dep_node.qa_critique = q_res.get("finding", "Failed independent QA check")
                            status[dep] = NodeStatus.PENDING
                            status[qid] = NodeStatus.PENDING
                            if dep in results:
                                del results[dep]
                            if qid in results:
                                del results[qid]
                            b_act = {
                                "action": "BOUNCE_BACK",
                                "node": dep,
                                "bounced_by": qid,
                                "reason": dep_node.qa_critique[:120],
                                "attempt": retries[dep]
                            }
                            adaptive_actions.append(b_act)
                            bounced_claims.append(b_act)
                            if tracer:
                                tracer.event(dep, "bounced_by_qa", critique=dep_node.qa_critique[:100])

        # adaptive wave hook: TERMINATE weak branches, EXPAND weak evidence (real rerun)
        if adaptive:
            try:
                from .adaptive import decide_wave, apply_actions, LOW_CONF
                acts = decide_wave(graph, results, {k: v.value for k, v in status.items()})
                applied = apply_actions(graph, status, skips, acts, results)
                for a in applied:
                    if a["action"] == "EXPAND" and a["node"] in results:
                        nid = a["node"]
                        node = graph.nodes[nid]
                        if float(results[nid].get("confidence", 1.0)) < LOW_CONF:
                            dep_outs = {d: results[d].get("finding", "")
                                        for d in node.dependencies if d in results}
                            try:
                                extra = await run_node(
                                    node, dep_outs, client,
                                    node.model_assigned or "mock-medium")
                                spent_tokens += extra.get("tokens_in", 0) + extra.get("tokens_out", 0)
                                if float(extra.get("confidence", 0)) > float(
                                        results[nid].get("confidence", 0)):
                                    extra["latency_ms"] = results[nid].get("latency_ms", 0)
                                    extra["retries"] = results[nid].get("retries", 0)
                                    results[nid] = extra
                                    a["kept"] = "second-pass"
                                else:
                                    a["kept"] = "first-pass"
                                if tracer:
                                    tracer.event(nid, "expand-rerun",
                                                 confidence=extra.get("confidence"))
                            except Exception as e:
                                a["kept"] = f"rerun-failed: {e}"[:200]
                            adaptive_actions.append(a)
                # record TERMINATE/SKIP (REROUTE already recorded in run_one)
                for a in applied:
                    if a["action"] in ("TERMINATE", "SKIP") and a not in adaptive_actions:
                        adaptive_actions.append(a)
            except Exception:
                pass

    return {"status": {k: v.value for k, v in status.items()}, "results": results,
            "skips": skips, "retries": retries, "wall_ms": round((time.time() - loop_start) * 1000, 1),
            "adaptive_actions": adaptive_actions, "cache_hits": cache_hits,
            "spent_tokens": spent_tokens, "spent_cost_usd": round(spent_cost, 6),
            "standups": standups, "bounced_claims": bounced_claims}
