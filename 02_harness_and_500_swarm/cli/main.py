from __future__ import annotations
import asyncio, json, os, sys, time, uuid
import typer
from typing import Optional
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from harness.planning.planner import build_graph, build_graph_from_workflow
from harness.models.registry import ModelRegistry
from harness.models.client import make_client
from harness.optimization.optimizer import optimize_graph
from harness.execution.executor import run_end_to_end
from harness.observability.tracer import Tracer
from harness.observability.metrics import aggregate
from harness.observability.receipt import save_receipt

app = typer.Typer(help="Adaptive Graph Harness — efficient agentic execution")
RUNS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "runs"))

def _run_id(): return f"run_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

def _load_graph(path: str):
    from harness.core.graph import AGHGraph
    return AGHGraph.from_dict(json.load(open(path)))

def _save_graph(graph, path: str):
    json.dump(graph.to_dict(), open(path, "w"), indent=2)

@app.command()
def plan(task: str = "", mode: str = "naive", out: str = "graph.json",
        workflow: Optional[str] = None, groq_key: Optional[str] = None,
        max_nodes: int = 14, agents: int = 300):
    """Plan task -> DAG (no execution).

    Modes:
      naive     — naive serial chain (original, for optimizer benchmarking)
      hand      — hand-designed fan-out DAG
      llm       — call Groq to dynamically generate the DAG (Path A)
      team      — Grok-style Org Chart Lead: 5 departments & swarm headcount (300 agents)
      workflow  — load a YAML/JSON workflow file (Path B; use --workflow path)
    """
    import asyncio as _asyncio
    if workflow:
        _, g = build_graph_from_workflow(workflow)
        task = task or workflow
    elif mode in ("team", "org_chart"):
        key = groq_key or os.environ.get("GROQ_API_KEY", "")
        from harness.planning.planner import build_graph_from_org_chart
        brief, g = _asyncio.run(build_graph_from_org_chart(task, key, total_agents=agents, use_mock=not bool(key)))
        task = task or brief.get("goal", "")
        typer.echo(f"Org Chart: {agents} agents across 5 departments ({brief.get('headcount_allocation', {})})")
    elif mode == "llm":
        key = groq_key or os.environ.get("GROQ_API_KEY", "")
        if not key:
            typer.echo("ERROR: --mode llm requires GROQ_API_KEY or --groq-key", err=True)
            raise typer.Exit(1)
        if not task:
            typer.echo("ERROR: --mode llm requires a task argument", err=True)
            raise typer.Exit(1)
        from harness.planning.planner import build_graph_from_llm
        _, g = _asyncio.run(build_graph_from_llm(task, key, max_nodes=max_nodes))
    else:
        g = build_graph(task, mode=mode)
    _save_graph(g, out)
    typer.echo(f"nodes={len(g.nodes)} edges={len(g.edges())} -> {out}")
    typer.echo(g.ascii_render())

@app.command()
def optimize(graph_path: str = "graph.json", out: str = "graph_opt.json"):
    """Optimize a saved graph: DAG + routing + pruning (no execution)."""
    g = _load_graph(graph_path)
    reg = ModelRegistry()
    rep = optimize_graph(g, reg)
    _save_graph(g, out)
    typer.echo(json.dumps(rep, indent=2))
    typer.echo(f"saved -> {out}")

@app.command()
def run(task: str = "", strategy: str = "optimized", mock: bool = True,
        max_parallel: int = 4, groq_key: Optional[str] = None, mode: str = "naive",
        judge: bool = False, cache: bool = True, budget: bool = True,
        workflow: Optional[str] = None, max_nodes: int = 14, agents: int = 300,
        json_out: bool = typer.Option(False, "--json", help="Output machine-readable JSON receipt")):
    """Full pipeline: plan -> optimize -> execute -> receipt. (Gate 1-9 entry point)

    Planning modes (--mode):
      naive     — naive serial chain (optimizer baseline)
      hand      — hand-designed fan-out DAG
      llm       — Groq dynamically generates the DAG from the task (Path A)
      team      — Grok-style Org Chart Lead: 5 departments & swarm headcount (300 agents)

    YAML/JSON workflow (--workflow path/to/workflow.yaml):
      Loads a user-defined task graph directly, bypassing the built-in planner (Path B).
      The task argument is optional when --workflow is used.

    Examples:
      # Team Swarm mode (Grok Org Chart Lead + 300 Swarm Agents):
      run "Map 150 AI coding tools" --mode team --mock true

      # LLM-planned real execution:
      run "Audit auth module for SQL injection" --mock false --mode llm

      # YAML workflow real execution:
      run --workflow workloads/coding/security_audit.yaml --mock false
    """
    asyncio.run(_run(task, strategy, mock, max_parallel, groq_key, mode, judge, cache, budget,
                     workflow=workflow, max_nodes=max_nodes, agents=agents, json_out=json_out))


async def _run(task, strategy, mock, max_parallel, groq_key, mode, judge=False,
               use_cache=True, use_budget=True, workflow=None, max_nodes=14, agents=300,
               json_out=False):
    rid = _run_id()
    key = groq_key or os.environ.get("GROQ_API_KEYS", "") or os.environ.get("GROQ_API_KEY", "")
    use_real = not mock
    client = make_client(use_mock=mock, api_key=key)
    reg = ModelRegistry()
    # planning — Path B (workflow file) > Path A (llm) > Path Team (org chart) > built-in decomposer
    if workflow:
        task_from_file, g = build_graph_from_workflow(workflow)
        task = task or task_from_file
    elif mode in ("team", "org_chart"):
        from harness.planning.planner import build_graph_from_org_chart
        brief, g = await build_graph_from_org_chart(task, key, total_agents=agents, use_mock=mock)
        task = task or brief.get("goal", "")
        if brief.get("headcount_allocation"):
            typer.echo(f"Team Lead Org Chart Headcount: {brief['headcount_allocation']}")
    elif mode == "llm":
        if not key:
            raise typer.BadParameter("--mode llm requires GROQ_API_KEY env var or --groq-key")
        from harness.planning.planner import build_graph_from_llm
        task, g = await build_graph_from_llm(task, key, max_nodes=max_nodes)
    else:
        g = build_graph(task, mode="hand" if strategy in ("static",) else mode)
    edges_orig = len(g.edges())
    nodes_planned = len(g.nodes)
    opt_rep, skip_nodes = {}, set()
    if strategy in ("optimized", "adaptive"):
        if strategy == "adaptive":
            # adaptive defers skip decisions to runtime (live confidence), no static pre-prune
            opt_rep = optimize_graph(g, reg, use_real=use_real, skip_threshold=999)
            skip_nodes = set()
        else:
            opt_rep = optimize_graph(g, reg, use_real=use_real)
            skip_nodes = {s["node"] for s in opt_rep.get("skip_candidates", [])}
    elif strategy == "static":
        # hand graph already; still route for measurement but no pruning
        opt_rep = optimize_graph(g, reg, use_real=use_real, skip_threshold=999)
        skip_nodes = set()
    elif strategy == "sequential":
        # force a total chain order for baseline
        from harness.core.graph import AGHGraph
        order = list(g.nodes.keys())
        g2 = AGHGraph()
        prev = None
        for nid in order:
            n = g.nodes[nid].model_copy()
            n.dependencies = [prev] if prev else []
            n.model_assigned = reg.resolve("mock-medium" if mock else "strong_real")
            g2.add_node(n)
            prev = nid
        g = g2
        opt_rep = {"baseline": "sequential-chain"}
    elif strategy == "parallel":
        for n in g.nodes.values():
            n.dependencies = [] if n.id == "research_overview" else ["research_overview"]
            n.model_assigned = reg.resolve("mock-medium" if mock else "strong_real")
        from harness.core.graph import AGHGraph as _G
        g2 = _G()
        for n in g.nodes.values(): g2.add_node(n)
        g = g2
        opt_rep = {"baseline": "naive-parallel"}
    else:
        raise typer.BadParameter("strategy must be sequential|parallel|static|optimized|adaptive")
    if strategy in ("static", "sequential", "parallel"):
        for n in g.nodes.values():
            if not n.model_assigned:
                n.model_assigned = reg.resolve("mock-medium" if mock else "strong_real")

    tracer = Tracer(rid)
    synth_model = reg.resolve("mock-strong" if mock else "strong_real")
    # efficient-AI wiring: cache + token/cost budget from configs/budgets.yaml
    cache_obj = None
    if use_cache:
        try:
            from harness.cache.cache import FileCache
            cache_obj = FileCache()
        except Exception:
            cache_obj = None
    budget_cfg = None
    if use_budget:
        try:
            import yaml
            b = yaml.safe_load(open("configs/budgets.yaml")) or {}
            d = b.get("default_budget", {})
            budget_cfg = {"max_tokens": d.get("max_tokens", 50000),
                          "max_cost_usd": d.get("max_cost_usd", 1.0)}
        except Exception:
            budget_cfg = {"max_tokens": 50000, "max_cost_usd": 1.0}
    res = await run_end_to_end(g, client, tracer, skip_nodes=skip_nodes,
                               synth_model=synth_model, max_parallel=1 if strategy == "sequential" else max_parallel,
                               cache=cache_obj, budget=budget_cfg,
                               adaptive=(strategy == "adaptive"), registry=reg)
    eff_parallel = 1 if strategy == "sequential" else max_parallel
    m = aggregate(g, res, reg, synth_tokens=res.get("synth_tokens", (0, 0)), synth_model=synth_model)
    try:
        from evals import evaluate_run
        eval_report = evaluate_run(g, res, tracer.to_list(), max_parallel=eff_parallel, registry=reg)
    except Exception as e:
        eval_report = {"error": str(e)[:200]}
    baseline_tokens = nodes_planned * 900  # rough unoptimized reference
    avoided = max(0, baseline_tokens - m["total_tokens"])
    receipt = {"run_id": rid, "task": task, "strategy": strategy, "mock": mock,
               "graph": {"nodes_planned": nodes_planned, "nodes_executed": m["nodes_executed"],
                         "nodes_skipped": m["nodes_skipped"], "edges_original": edges_orig,
                         "edges_optimized": len(g.edges())},
               "compute": {"input_tokens": m["input_tokens"], "output_tokens": m["output_tokens"],
                           "total_tokens": m["total_tokens"], "cost_usd": m["cost_usd"],
                           "latency_ms": m["latency_ms"], "critical_path_ms": m["latency_ms"],
                           "critical_path": m["critical_path"]},
               "optimization": {"edges_removed": edges_orig - len(g.edges()),
                                "opt_report": opt_rep,
                                "estimated_tokens_avoided": avoided,
                                "compute_avoidance_rate": round(avoided / max(1, baseline_tokens), 3),
                                "cache_hits": res.get("cache_hits", 0),
                                "deduped": res.get("deduped", 0),
                                "adaptive_actions": res.get("adaptive_actions", []),
                                "standups": res.get("standups", []),
                                "bounced_claims": res.get("bounced_claims", [])},
               "reliability": {"retries": m["retries"], "failures": m["nodes_failed"],
                               "verification": res.get("verification", {})},
               "trace": tracer.to_list(), "status": res["status"],
               "evals": eval_report,
               "synthesis": res.get("synthesis", ""),
               "deliverables": res.get("deliverables", {})}
    # content-grounded quality (always) + optional LLM rubric judge (live only)
    try:
        from benchmarks.evaluation.score import evidence_score, judge_quality
        receipt["quality"] = evidence_score(receipt)
        if judge and use_real:
            j = await judge_quality(receipt["synthesis"], task, client, synth_model)
            receipt["quality"]["judge"] = j
            if isinstance(j.get("judge_overall"), (int, float)):
                receipt["quality"]["judge_overall"] = j["judge_overall"]
    except Exception as e:
        receipt["quality"] = {"quality": 0.0, "error": str(e)[:200]}
    path = save_receipt(RUNS, rid, receipt)
    if json_out:
        typer.echo(json.dumps(receipt, indent=2))
        return
    # CLI pretty output (spec section 14)
    typer.echo("Adaptive Graph Harness\n" + "─" * 44)
    typer.echo(f"Graph: {nodes_planned} nodes, {edges_orig} edges -> {len(g.edges())} optimized")
    typer.echo(f"Routing: " + ", ".join(f"{n.id}={n.model_assigned}" for n in list(g.nodes.values())[:6]))
    typer.echo(f"Skipped: {sorted(skip_nodes) or 'none'}")
    for nid, st in res["status"].items():
        mark = {"SUCCESS": "✓", "SKIPPED": "⊘", "FAILED": "✗", "TIMEOUT": "⏱", "BLOCKED": "■"}.get(st, "·")
        typer.echo(f"  {mark} {nid}: {st}")
    if res.get("standups"):
        typer.echo("\nDepartment Standups (Span of Control):")
        for line in res["standups"][-1].get("lines", []):
            typer.echo(f"  • {line}")
    if res.get("bounced_claims"):
        typer.echo(f"\nQA Bounce-Backs: {len(res['bounced_claims'])} claims bounced back upstream")
    typer.echo("─" * 44 + "\nRESULT\n" + receipt["synthesis"][:1200])
    if res.get("deliverables", {}).get("full_bundle"):
        typer.echo("─" * 44 + "\nTEAM DELIVERABLES BUNDLE\n" + res["deliverables"]["full_bundle"][:1500])
    typer.echo("─" * 44 + "\nExecution receipt")
    typer.echo(f"Nodes planned/executed/skipped: {nodes_planned}/{m['nodes_executed']}/{m['nodes_skipped']}")
    typer.echo(f"Tokens in/out/total: {m['input_tokens']}/{m['output_tokens']}/{m['total_tokens']}")
    typer.echo(f"Cost: ${m['cost_usd']}  Latency: {m['latency_ms']/1000:.1f}s  Retries: {m['retries']}")
    typer.echo(f"Computation avoided: tokens {avoided} ({receipt['optimization']['compute_avoidance_rate']*100:.1f}%)")
    typer.echo(f"receipt -> {path}")

@app.command()
def execute(graph_path: str = "graph_opt.json", mock: bool = True):
    """Execute a saved graph file."""
    asyncio.run(_execute(graph_path, mock))

async def _execute(graph_path, mock):
    from harness.core.graph import AGHGraph
    g = AGHGraph.from_dict(json.load(open(graph_path)))
    reg = ModelRegistry()
    client = make_client(use_mock=mock)
    for n in g.nodes.values():
        if not n.model_assigned: n.model_assigned = reg.resolve("mock-medium")
    tracer = Tracer("exec")
    res = await run_end_to_end(g, client, tracer, synth_model=reg.resolve("mock-strong"))
    typer.echo(json.dumps({k: v for k, v in res.items() if k in ("status", "reduced_count", "verification")}, indent=2))
    typer.echo(res.get("synthesis", "")[:1500])

@app.command()
def benchmark(config: str = "configs/experiments/optimized.yaml", task: str = "Compare vLLM, SGLang and TensorRT-LLM for LLM inference", mock: bool = True):
    """Run one experiment config end-to-end (reproducible manifest)."""
    import yaml
    cfg = yaml.safe_load(open(config))
    strategy = cfg.get("strategy", "optimized")
    asyncio.run(_run(task, strategy, mock, 4, None, "naive"))
    # save manifest copy
    manifest = {"config": cfg, "task": task}
    os.makedirs("experiments/manifests", exist_ok=True)
    json.dump(manifest, open(f"experiments/manifests/{cfg.get('name','exp')}.json", "w"), indent=2)

@app.command()
def compare(runs_dir: str = "runs", plot: bool = False):
    """Compare receipts: cost-quality frontier table."""
    import glob
    try:
        from benchmarks.evaluation.score import quality_score
    except Exception:
        quality_score = lambda r: r.get("quality", {}).get("quality", 0.0) or 0.0
    rows = []
    for f in glob.glob(os.path.join(runs_dir, "*.json")):
        try: r = json.load(open(f)); rows.append(r)
        except Exception: pass
    if not rows:
        typer.echo("no runs found"); return
    typer.echo(f"{'run_id':28} {'strategy':10} {'tokens':>7} {'cost':>9} {'lat_ms':>8} {'exec':>4} {'skip':>4} {'qual':>6}")
    for r in sorted(rows, key=lambda x: x.get("compute", {}).get("cost_usd", 0)):
        c = r.get("compute", {}); g = r.get("graph", {})
        try: q = quality_score(r)
        except Exception: q = 0.0
        typer.echo(f"{r.get('run_id','?')[:28]:28} {r.get('strategy','?'):10} {c.get('total_tokens',0):>7} {c.get('cost_usd',0):>9} {c.get('latency_ms',0):>8} {g.get('nodes_executed',0):>4} {g.get('nodes_skipped',0):>4} {q:>6}")
    if plot:
        try:
            from analysis.frontier import frontier
            rep = frontier(runs_dir)
            typer.echo(json.dumps(rep, indent=2))
        except Exception as e:
            typer.echo(f"plot failed: {e}")


@app.command()
def ablate(task: str = "Compare vLLM, SGLang and TensorRT-LLM for LLM inference",
           mock: bool = True):
    """Per-component ablation: full vs no-dag/no-routing/no-skip/no-verify/no-cache."""
    import csv
    variants = ["full", "no-dag", "no-routing", "no-skip", "no-verify", "no-cache"]
    results = []
    for v in variants:
        asyncio.run(_run_ablation(task, mock, v, results))
    os.makedirs("analysis/tables", exist_ok=True)
    with open("analysis/tables/ablation.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["variant", "tokens", "cost", "latency_ms",
                                          "quality", "exec", "skip", "cache_hits", "deduped"])
        w.writeheader()
        w.writerows(results)
    base = next(r for r in results if r["variant"] == "full")
    for r in results:
        if r["variant"] == "full":
            continue
        dt = r["tokens"] - base["tokens"]
        typer.echo(f"{r['variant']}: tokens {r['tokens']} ({dt:+d} vs full), "
                   f"cost {r['cost']}, quality {r['quality']}, exec {r['exec']}")
    typer.echo("wrote analysis/tables/ablation.csv")


async def _run_ablation(task, mock, variant, results):
    from harness.planning.planner import build_graph
    from harness.models.registry import ModelRegistry
    from harness.models.client import make_client
    from harness.optimization.optimizer import optimize_graph
    from harness.execution.executor import run_end_to_end
    from harness.observability.tracer import Tracer
    from harness.observability.metrics import aggregate
    from benchmarks.evaluation.score import evidence_score
    reg = ModelRegistry()
    client = make_client(use_mock=mock)
    g = build_graph(task)
    do_dag = variant != "no-dag"
    do_routing = variant != "no-routing"
    do_skip = variant != "no-skip"
    opt = optimize_graph(g, reg, use_real=not mock, do_dag=do_dag,
                         do_routing=do_routing, do_skip=do_skip)
    skip_nodes = {s["node"] for s in opt.get("skip_candidates", [])}
    cache_obj = None
    if variant != "no-cache":
        try:
            import os as _os
            from harness.cache.cache import FileCache
            _p = f"experiments/cache_ablate_{variant}.json"
            try:
                _os.remove(_p)
            except Exception:
                pass
            cache_obj = FileCache(path=_p)
        except Exception:
            pass
    tracer = Tracer(f"abl-{variant}")
    synth_model = reg.resolve("mock-strong" if mock else "strong_real")
    res = await run_end_to_end(g, client, tracer, skip_nodes=skip_nodes,
                               synth_model=synth_model, verify=(variant != "no-verify"),
                               cache=cache_obj, adaptive=False, registry=reg)
    m = aggregate(g, res, reg, synth_tokens=res.get("synth_tokens", (0, 0)), synth_model=synth_model)
    fake_receipt = {"synthesis": res.get("synthesis", ""), "trace": tracer.to_list(),
                    "status": res["status"],
                    "reliability": {"verification": res.get("verification", {})}}
    try:
        q = evidence_score(fake_receipt)["quality"]
    except Exception:
        q = 0.0
    results.append({"variant": variant, "tokens": m["total_tokens"], "cost": m["cost_usd"],
                    "latency_ms": m["latency_ms"], "quality": q,
                    "exec": m["nodes_executed"], "skip": m["nodes_skipped"],
                    "cache_hits": res.get("cache_hits", 0), "deduped": res.get("deduped", 0)})

@app.command()
def inspect(run_id: str):
    """Show full receipt for a run."""
    import glob
    cands = glob.glob(os.path.join(RUNS, f"*{run_id}*.json"))
    if not cands: typer.echo("not found"); return
    typer.echo(open(cands[0]).read()[:6000])

@app.command()
def graph(run_id: str):
    """ASCII graph of a run (nodes + status)."""
    import glob
    cands = glob.glob(os.path.join(RUNS, f"*{run_id}*.json"))
    if not cands: typer.echo("not found"); return
    r = json.load(open(cands[0]))
    typer.echo(json.dumps({"status": r.get("status"), "critical_path": r.get("compute", {}).get("critical_path")}, indent=2))

@app.command()
def cost(run_id: str):
    """Cost breakdown of a run."""
    import glob
    cands = glob.glob(os.path.join(RUNS, f"*{run_id}*.json"))
    if not cands: typer.echo("not found"); return
    r = json.load(open(cands[0]))
    typer.echo(json.dumps({"compute": r.get("compute"), "graph": r.get("graph"), "optimization": {k: v for k, v in r.get("optimization", {}).items() if k != "opt_report"}}, indent=2))

@app.command()
def trace(run_id: str):
    """Event trace of a run."""
    import glob
    cands = glob.glob(os.path.join(RUNS, f"*{run_id}*.json"))
    if not cands: typer.echo("not found"); return
    r = json.load(open(cands[0]))
    for e in r.get("trace", []): typer.echo(str(e))


@app.command("eval")
def eval_run_cmd(
    run_id: str,
    max_parallel: int = 4,
    json_out: bool = typer.Option(False, "--json", help="Output machine-readable JSON evaluation report"),
):
    """Run critical-path, agent profiling, overhead, and concurrency analysis on a receipt."""
    import glob
    from evals import evaluate_receipt

    cands = glob.glob(os.path.join(RUNS, f"*{run_id}*.json"))
    if not cands:
        typer.echo("not found", err=True)
        raise typer.Exit(1)
    r = json.load(open(cands[0]))
    rep = r.get("evals")
    if not isinstance(rep, dict) or "critical_path" not in rep:
        rep = evaluate_receipt(r, max_parallel=max_parallel)

    if json_out:
        typer.echo(json.dumps(rep, indent=2))
        return

    cp = rep["critical_path"]
    prof = rep["agent_profiling"]
    comm = rep["communication_overhead"]
    conc = rep["concurrency"]
    s = prof["summary"]

    typer.echo(f"Evaluation Report: {r.get('run_id', run_id)} ({r.get('strategy', '?')})\n" + "─" * 64)
    typer.echo(
        f"Critical Path: {cp['critical_path_ms']}ms ({cp['critical_path_length']} hops) | "
        f"Bottleneck: {cp['bottleneck_agent']} ({cp['bottleneck_ms']}ms, {cp['bottleneck_share_pct']}%)"
    )
    typer.echo("  Path: " + " -> ".join(cp["critical_path_nodes"]))
    typer.echo(
        f"Agent Latency: mean={s['mean_ms']}ms  p50={s['p50_ms']}ms  p95={s['p95_ms']}ms  "
        f"p99={s['p99_ms']}ms  max={s['max_ms']}ms"
    )
    typer.echo("Top Time-Consuming Agents:")
    for a in prof["top_agents"]:
        typer.echo(
            f"  - {a['node_id']:24} {a['latency_ms']:>7}ms ({a['share_of_total_time_pct']:>5}%)  "
            f"toks={a['total_tokens']:>5}  cost=${a['cost_usd']:.5f}  model={a['model']}"
        )
    typer.echo(
        f"Communication Overhead: handoff_delay={comm['total_handoff_delay_ms']}ms "
        f"(mean={comm['mean_handoff_delay_ms']}ms) | orch_overhead={comm['orchestration_overhead_ms']}ms "
        f"({comm['overhead_pct']}%) | ctx_tokens={comm['context_transfer_tokens']}"
    )
    typer.echo(
        f"Concurrency: peak={conc['peak_concurrency']}/{conc['max_parallel_configured']}  "
        f"mean={conc['mean_concurrency']}  util={conc['concurrency_utilization_pct']}%  "
        f"speedup={conc['parallel_speedup']}x  parallel={conc['is_parallel']}"
    )


@app.command()
def counterfactual(
    task: str = "Compare vLLM, SGLang and TensorRT-LLM for LLM inference",
    mock: bool = True,
    groq_key: Optional[str] = None,
    json_out: bool = typer.Option(False, "--json", help="Output machine-readable JSON counterfactual report"),
    out: Optional[str] = typer.Option(None, "--out", help="Optional path to save JSON report"),
):
    """Simulate and compare 6 counterfactual execution configurations + cost-latency tradeoffs."""
    from evals import run_counterfactual_suite

    key = groq_key or os.environ.get("GROQ_API_KEYS", "") or os.environ.get("GROQ_API_KEY", "")
    rep = asyncio.run(run_counterfactual_suite(task=task, mock=mock, api_key=key))
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        json.dump(rep, open(out, "w"), indent=2)

    if json_out:
        typer.echo(json.dumps(rep, indent=2))
        return

    typer.echo(f"Counterfactual Simulation: {task}\n" + "─" * 104)
    typer.echo(
        f"{'config':22} {'p50':>6} {'p95':>6} {'p99':>6} {'wall_ms':>8} {'tokens':>7} "
        f"{'cost/ok':>9} {'qual':>5} {'q_ret':>5} {'cp_hop':>6} {'cp_ms':>7} {'conc':>5}"
    )
    for row in rep["scenarios"]:
        typer.echo(
            f"{row['name']:22} {row['p50_ms']:>6.1f} {row['p95_ms']:>6.1f} {row['p99_ms']:>6.1f} "
            f"{row['total_time_ms']:>8.1f} {row['total_tokens']:>7} "
            f"{row['cost_per_success_usd']:>9.6f} {row['quality']:>5.3f} {row['quality_retention']:>5.3f} "
            f"{row['critical_path_length']:>6} {row['critical_path_ms']:>7.1f} {row['peak_concurrency']:>5}"
        )
    tr = rep["tradeoffs"]
    typer.echo("─" * 104)
    typer.echo(f"Pareto Frontier: {', '.join(tr['pareto_frontier'])}")
    typer.echo(
        f"Best Balance: {tr['best_balance']} | Cheapest: {tr['cheapest']} | "
        f"Fastest: {tr['fastest']} | Highest Quality: {tr['highest_quality']}"
    )

@app.command()
def reproduce(manifest: str):
    """Re-run an experiment manifest."""
    m = json.load(open(manifest))
    asyncio.run(_run(m["task"], m["config"].get("strategy", "optimized"), True, 4, None, "naive"))


@app.command()
def doctor():
    """Environment, dependencies, and API pool health check for agents."""
    import sys
    from harness.models.client import GroqClient
    keys = GroqClient().api_keys
    report = {
        "status": "HEALTHY",
        "python_version": sys.version.split()[0],
        "python_ok": sys.version_info >= (3, 10),
        "os": sys.platform,
        "active_groq_keys": len(keys),
        "rpm_capacity": len(keys) * int(os.environ.get("GROQ_RPM_PER_KEY", 25)),
        "configs": {
            "models.yaml": os.path.exists("configs/models.yaml"),
            "budgets.yaml": os.path.exists("configs/budgets.yaml"),
            "feature_map": os.path.exists("FEATURE_MAP.json")
        }
    }
    if not report["python_ok"] or not all(report["configs"].values()):
        report["status"] = "UNHEALTHY"
    typer.echo(json.dumps(report, indent=2))
    if report["status"] != "HEALTHY":
        raise typer.Exit(1)


@app.command()
def verify(json_out: bool = typer.Option(False, "--json", help="Output machine-readable JSON verification receipt"),
           verbose: bool = False):
    """Full automated verification suite for agents (tests + invariants)."""
    import pytest
    t0 = time.time()
    pytest_args = ["-q"] if not verbose else ["-v"]
    exit_code = pytest.main(pytest_args)

    invariant_errors = []
    try:
        from harness.core.graph import AGHGraph
        from harness.core.node import Node
        g = AGHGraph()
        n1 = Node(id="a", provides=["p1"])
        n2 = Node(id="b", dependencies=["a"], requires=["p1"])
        g.add_node(n1)
        g.add_node(n2)
        errs = g.validate()
        if errs:
            invariant_errors.extend(errs)
    except Exception as e:
        invariant_errors.append(str(e))

    passed = (exit_code == 0 and not invariant_errors)
    report = {
        "status": "PASSED" if passed else "FAILED",
        "pytest_exit_code": int(exit_code),
        "invariants_ok": len(invariant_errors) == 0,
        "invariant_errors": invariant_errors,
        "elapsed_seconds": round(time.time() - t0, 2),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ")
    }
    if json_out:
        typer.echo(json.dumps(report, indent=2))
    else:
        symbol = "✓" if passed else "✗"
        typer.echo(f"\n{symbol} Agent Verification: {report['status']} (in {report['elapsed_seconds']}s)")
        if invariant_errors:
            typer.echo(f"Invariant Errors: {invariant_errors}")
    if not passed:
        raise typer.Exit(1)


@app.command("map")
def feature_map(format: str = typer.Option("json", "--format", help="Format: json | markdown")):
    """Output structured feature map for agents."""
    if format.lower() in ("md", "markdown"):
        path = "FEATURE_MAP.md"
        if os.path.exists(path):
            typer.echo(open(path, encoding="utf-8").read())
            return
    path = "FEATURE_MAP.json"
    if os.path.exists(path):
        typer.echo(open(path, encoding="utf-8").read())
    else:
        typer.echo(json.dumps({"error": "FEATURE_MAP.json not found"}, indent=2))


if __name__ == "__main__":
    app()
