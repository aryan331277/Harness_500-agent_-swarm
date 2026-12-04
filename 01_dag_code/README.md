# 01 — Adaptive Graph Harness: Core DAG Engine & Optimizer

> **Verbatim copy of the core DAG execution optimizer.**  
> For the full multi-agent harness, 500-agent swarm relay, and generated platform codebase, see [`../02_harness_and_500_swarm/`](../02_harness_and_500_swarm/).

---

## What This Folder Contains

This directory isolates the foundational **compiler-style DAG execution engine**—free of the 500-agent swarm scripts, departmental org-chart orchestrators, and generated 110-file target codebases—so reviewers can read and run the graph optimization architecture directly.

```
task ─► planner ─► DAG ─► optimizer (dag + routing + pruning) ─► wave scheduler
     ─► fresh-context verify ─► deterministic reduce ─► synthesize ─► receipt
```

---

## Directory Map

| Path | Purpose | Key Files |
|---|---|---|
| `harness/core/` | Tier-0 DAG invariants, Pydantic node schema, `requires`/`provides` contracts, monotonic `NodeStatus` state machine | `graph.py`, `node.py`, `contract.py`, `state.py` |
| `harness/optimization/` | Fake-edge detection, NetworkX transitive reduction, cost-latency-quality model routing, expected-value (EV) pruning | `dag.py`, `optimizer.py`, `routing.py`, `pruning.py`, `cost_model.py` |
| `harness/planning/` | Serial/fan-out decomposer, dynamic LLM DAG planner, declarative YAML workflow loader | `planner.py`, `decomposer.py`, `llm_planner.py`, `workflow_loader.py`, `prompts.py` |
| `harness/execution/` | Wave-based async scheduler, adaptive runtime hooks (`SKIP`/`TERMINATE`/`EXPAND`/`REROUTE`), retries, timeouts | `scheduler.py`, `executor.py`, `adaptive.py`, `worker.py`, `retry.py`, `timeout.py` |
| `harness/cache/` | Model-keyed file cache + Jaccard-0.85 semantic deduplication | `cache.py` |
| `harness/verification/` | Fresh-context semantic verifier and validators | `verifier.py`, `validators.py` |
| `harness/models/` | Configurable model registry, token pricing, `MockClient` & sliding-window `GroqClient` | `registry.py`, `pricing.py`, `client.py` |
| `harness/observability/` | Per-node execution tracer, metrics aggregator, JSON receipt writer | `tracer.py`, `metrics.py`, `receipt.py` |
| `evals/` | 6-axis execution profiler (weighted critical-path, agent profiling, handoff overhead, sweep-line concurrency, Pareto tradeoffs) & counterfactual simulator | `profiler.py`, `counterfactual.py`, `run_evals.py`, `results/` |
| `cli/` | Typer CLI (`plan`, `optimize`, `run`, `execute`, `eval`, `counterfactual`, `ablate`, `compare`, `verify`, `doctor`) | `main.py` |
| `workloads/` | Declarative YAML DAG workloads (`coding`, `reasoning`, `research`) | `security_audit.yaml`, `investment_research.yaml` |
| `configs/` | Model tiers, token/cost budgets, and reproducible experiment configs | `models.yaml`, `budgets.yaml`, `experiments/*.yaml` |
| `benchmarks/` | Baseline runners (`sequential`, `parallel`, `static`, `optimized`, `adaptive`) and content-grounded quality scoring | `runners/runner.py`, `evaluation/score.py` |
| `analysis/` | Cost-quality frontier plotting and ablation CSV outputs | `frontier.py`, `tables/ablation.csv`, `tables/frontier.csv` |
| `experiments/` | Live vLLM/SGLang/TensorRT-LLM benchmark records and gap-fix verification logs | `LIVE_RESULTS_vLLM_20260905.md`, `GAPFIX_VERIFICATION.md` |
| `tests/` | Unit, integration, failure-recovery, determinism, and eval tests (21 tests) | `unit/`, `integration/`, `failure/`, `determinism/` |

---

## The Three Optimizers

1. **Structural DAG Optimization (`harness/optimization/dag.py`)**
   - Detects fake dependency edges where `A.provides ∩ B.requires == ∅` and all `B.requires` remain satisfiable.
   - Applies `networkx.transitive_reduction` while preserving DAG connectivity.
   - Example: reduces naive 5-edge research chains down to 2 parallel edges.

2. **Cost-Aware Model Routing (`harness/optimization/routing.py`, `cost_model.py`)**
   - Minimizes `α·cost + β·latency + γ·quality_loss` subject to `quality ≥ threshold`.
   - Routes extraction/classification tasks to cheap models (`gpt-oss-20b` / `mock-cheap`) and reasoning/synthesis tasks to strong models (`gpt-oss-120b` / `mock-strong`).

3. **Expected-Value Pruning & Adaptive Runtime (`harness/optimization/pruning.py`, `harness/execution/adaptive.py`)**
   - Computes `EV = expected_quality_gain / expected_execution_cost` from difficulty, user-intent relevance, verification weight, and budget pressure.
   - Static pruning skips low-EV optional branches pre-execution; adaptive runtime applies wave-0 `SKIP`, per-wave `TERMINATE` / `EXPAND`, and `REROUTE` on timeouts.

---

## Quickstart (Run Standalone Inside `01_dag_code/`)

```bash
cd 01_dag_code

# 1. Run the DAG unit, integration, determinism, failure & eval tests (21 tests)
py -m pytest -q

# 2. Run an end-to-end optimized DAG workload (deterministic mock mode)
py -m cli.main run --task "Compare vLLM, SGLang and TensorRT-LLM for LLM inference" --mock --strategy optimized --no-cache

# 3. Run the 6-configuration counterfactual simulation (sequential, original, parallelism, reduced agents, alt routing, alt decomposition)
py -m cli.main counterfactual

# 4. Run component ablations (full vs no-dag / no-routing / no-skip / no-verify / no-cache)
py -m cli.main ablate
```

For live execution on Groq, copy `.env.example` to `.env` and supply `GROQ_API_KEY` (or `GROQ_API_KEYS`), then pass `--no-mock`.
