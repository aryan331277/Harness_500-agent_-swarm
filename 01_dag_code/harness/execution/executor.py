from __future__ import annotations
import time
from ..core.graph import AGHGraph
from ..models.client import LLMClient
from ..observability.tracer import Tracer
from .scheduler import execute_graph
from ..verification.verifier import verify_result
from ..planning.prompts import SYNTH_SYSTEM


def deterministic_reduce(results: dict) -> dict:
    # sort/filter/dedupe structured outputs without LLM (+ semantic Jaccard dedup)
    try:
        from ..cache.cache import jaccard
    except Exception:
        jaccard = None
    seen, merged = set(), {}
    deduped = 0
    for nid, r in results.items():
        f = str(r.get("finding", ""))[:500]
        key = f[:120].lower().strip()
        if key and key in seen:
            deduped += 1
            continue
        dup = False
        if jaccard:
            for kept in merged.values():
                if jaccard(f, str(kept.get("finding", ""))[:500]) >= 0.85:
                    dup = True
                    deduped += 1
                    break
        if dup:
            continue
        if key:
            seen.add(key)
        merged[nid] = r
    merged["_deduped"] = deduped
    return merged


async def synthesize(findings: dict, client: LLMClient, model: str) -> tuple[str, int, int]:
    valid = {k: v for k, v in findings.items() if not k.startswith("_")}
    # Prioritize higher-tier outputs (editorial, build) then sample workers
    hi_tier = [f"- {nid}: {str(r.get('finding',''))[:300]}" for nid, r in valid.items() if nid.startswith(("editorial_", "build_"))]
    if not hi_tier:
        hi_tier = [f"- {nid}: {str(r.get('finding',''))[:300]}" for nid, r in list(valid.items())[:25]]
    else:
        sample_qa = [f"- {nid}: {str(r.get('finding',''))[:200]}" for nid, r in valid.items() if nid.startswith("qa_")][:10]
        hi_tier.extend(sample_qa)
    ctx = "\n".join(hi_tier[:30])
    msgs = [{"role": "system", "content": SYNTH_SYSTEM},
            {"role": "user", "content": f"Merge these findings into a final report:\n{ctx}"}]
    return await client.generate(msgs, model=model, max_tokens=1000)


async def synthesize_team_deliverables(findings: dict, client: LLMClient, model: str) -> dict:
    """Multi-format output: Ranked Report + Master Table + Dashboard/Viz + Slide Deck."""
    valid = {k: v for k, v in findings.items() if not k.startswith("_")}
    # In a 150-300 agent swarm, aggregate the editorial and build outputs plus QA verification samples
    deliv_lines = [f"- [{nid}] {str(r.get('finding',''))[:300]}" for nid, r in valid.items() if nid.startswith(("editorial_", "build_"))]
    if not deliv_lines:
        deliv_lines = [f"- [{nid}] {str(r.get('finding',''))[:300]}" for nid, r in list(valid.items())[:25]]
    else:
        deliv_lines.extend([f"- [{nid}] {str(r.get('finding',''))[:200]}" for nid, r in valid.items() if nid.startswith("qa_")][:12])
        deliv_lines.extend([f"- [{nid}] {str(r.get('finding',''))[:200]}" for nid, r in valid.items() if nid.startswith("data_")][:8])
    ctx = "\n".join(deliv_lines[:35])
    prompt = (
        f"Verified Findings Across Departments:\n{ctx}\n\n"
        "Synthesize the final bundle across all departments:\n"
        "# 1. RANKED REPORT: Executive summary and ranked evaluation\n"
        "# 2. MASTER TABLE: Structured markdown table with entity, specs, and sources\n"
        "# 3. DASHBOARD: Interactive metrics summary or visualization code\n"
        "# 4. PRESENTATION DECK: 5-slide executive presentation outline"
    )
    msgs = [
        {"role": "system", "content": "You are the Team Lead / Editorial Director shipping final team deliverables."},
        {"role": "user", "content": prompt}
    ]
    text, tin, tout = await client.generate(msgs, model=model, max_tokens=1500)
    return {"full_bundle": text, "tokens": (tin, tout)}


async def run_end_to_end(graph: AGHGraph, client: LLMClient, tracer: Tracer,
                         skip_nodes: set[str] | None = None, verify: bool = True,
                         synth_model: str = "mock-strong", max_parallel: int = 4,
                         cache=None, budget: dict | None = None, adaptive: bool = False,
                         registry=None) -> dict:
    sched = await execute_graph(graph, client, tracer, max_parallel=max_parallel,
                                skip_nodes=skip_nodes, cache=cache, budget=budget,
                                adaptive=adaptive, registry=registry)
    reduced = deterministic_reduce({k: v for k, v in sched["results"].items() if "finding" in v})
    deduped = int(reduced.pop("_deduped", 0))
    ver_report = {}
    if verify:
        for nid, r in list(reduced.items()):
            node = graph.nodes[nid]
            if node.verification_required:
                v = await verify_result(r, client, model=synth_model)
                ver_report[nid] = v
                if not v["pass"]:
                    r["verification"] = "FAIL"
    text, tin, tout = await synthesize(reduced, client, model=synth_model)

    deliverables = {}
    is_team_graph = any(bool(getattr(n, "department", "")) for n in graph.nodes.values())
    if is_team_graph:
        deliv = await synthesize_team_deliverables(reduced, client, model=synth_model)
        deliverables = deliv

    # finding excerpts into trace for content-grounded quality scoring
    if tracer is not None:
        try:
            for nid, r in reduced.items():
                tracer.event(nid, "success", finding=str(r.get("finding", ""))[:600])
        except Exception:
            pass
    return {**sched, "reduced_count": len(reduced), "deduped": deduped,
            "verification": ver_report, "synthesis": text, "synth_tokens": (tin, tout),
            "deliverables": deliverables}
