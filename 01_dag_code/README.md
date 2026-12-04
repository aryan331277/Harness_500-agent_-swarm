# 01 — Adaptive Graph Harness: Core DAG Engine & Optimizer

> **Verbatim copy of the core DAG execution optimizer.**  
> Central question: **how much computation can we avoid while still producing the same-quality result?**  
> For the full multi-agent harness, 500-agent swarm relay, and generated platform codebase, see [`../02_harness_and_500_swarm/`](../02_harness_and_500_swarm/).

---

## Architecture Overview

This directory isolates the foundational **compiler-style DAG execution engine**—free of the 500-agent swarm scripts, departmental org-chart orchestrators, and generated 110-file target codebases—so reviewers can read, audit, and run the graph optimization architecture directly.

```
task ─► planner (naive / hand / llm / yaml workflow)
     ─► DAG (AGHGraph + typed requires/provides contracts)
     ─► optimizer (fake-edge removal + transitive reduction + model routing + EV pruning)
     ─► wave scheduler (async max_parallel + cache + budget gate + adaptive hooks)
     ─► fresh-context verifier ─► deterministic Jaccard-0.85 reducer ─► synthesizer ─► receipt + evals
```

### Core Tier-0 Invariants (`harness/core/`)
- **`AGHGraph` (`graph.py`)**: Enforces strict Directed Acyclic Graph topology (`networkx.is_directed_acyclic_graph`), missing-dependency validation, topological ordering, and longest-path analysis.
- **`NodeStatus` (`state.py`)**: Monotonic finite state machine (`PENDING → READY → RUNNING → SUCCESS | SKIPPED | FAILED | TIMEOUT | BLOCKED`) preventing non-terminal scheduler deadlocks.
- **`Node` & `Contract` (`node.py`, `contract.py`)**: Strict Pydantic schemas carrying `dependencies`, `requires`, `provides`, `estimated_difficulty`, `intent_relevance`, `optional`, `verification_required`, and `model_policy`.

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
| `evals/` | 6-axis execution profiler & counterfactual simulator | `profiler.py`, `counterfactual.py`, `run_evals.py`, `results/` |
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
   - **Fake-edge detection**: Removes edge `A → B` when `A.provides ∩ B.requires == ∅` and all keys in `B.requires` remain satisfiable from remaining parents or roots.
   - **Transitive reduction**: Applies `networkx.transitive_reduction` while preserving connectivity.
   - *Measured impact*: Reduces naive 5-edge research chains down to 2 parallel edges.

2. **Cost-Aware Model Routing (`harness/optimization/routing.py`, `cost_model.py`)**
   - For each node, selects the model tier minimizing `α·cost + β·latency + γ·quality_loss` subject to `quality ≥ quality_threshold`.
   - Maps extraction/classification nodes to cheap models (`openai/gpt-oss-20b` / `mock-cheap`) while reserving strong models (`openai/gpt-oss-120b` / `mock-strong`) for reasoning and synthesis.

3. **Expected-Value Pruning & Adaptive Runtime (`harness/optimization/pruning.py`, `harness/execution/adaptive.py`)**
   - Computes `EV = expected_quality_gain / expected_execution_cost` from difficulty, user-intent relevance, verification weight, and budget pressure.
   - **Static pruning** skips low-EV optional nodes pre-execution; **adaptive runtime** enforces wave-0 `SKIP`, per-wave `TERMINATE` / `EXPAND` (real second evidence pass), and `REROUTE` to strong model on timeout.

---

## 6-Axis Profiling & Counterfactual Simulation (`evals/`)

Every `cli.main run` automatically embeds `receipt["evals"]`, and `evals/` provides standalone inspection and simulation:

| Capability | Module | What It Measures |
|---|---|---|
| **Critical-Path Analysis** | `evals/profiler.py` | Latency-weighted forward/backward pass, per-node `slack_ms`, `critical_path_ms`, `critical_path_length`, and `bottleneck_agent` |
| **Agent-Level Profiling** | `evals/profiler.py` | Per-agent latency, token/cost share %, `top_agents`, and `p50_ms` / `p95_ms` / `p99_ms` / `mean_ms` / `max_ms` |
| **Communication Overhead** | `evals/profiler.py` | Dependency `handoff_delay_ms`, `orchestration_overhead_ms` (`wall_ms - critical_path_ms`), and `context_transfer_tokens` |
| **Concurrency Analysis** | `evals/profiler.py` | Sweep-line over `[start_ms, end_ms]` trace intervals for `peak_concurrency`, `mean_concurrency`, `concurrency_utilization_pct`, and `parallel_speedup` |
| **Cost-Latency Tradeoffs** | `evals/profiler.py` | Non-dominated Pareto frontier across `(cost_usd, total_time_ms, quality)` and balanced ranking |
| **Counterfactual Simulation** | `evals/counterfactual.py` | Re-runs the same workload across 6 configs (`sequential`, `original`, `increased_parallelism`, `reduced_agents`, `alt_routing`, `alt_decomposition`) |

---

## Measured Results

### Live Groq Multi-Model Comparison (Task A: *Compare vLLM, SGLang and TensorRT-LLM*)
| Strategy | Tokens | Cost | Latency | Quality | Exec |
|---|---:|---:|---:|---:|---:|
| `optimized` | **5,998** *(−16.7%)* | **$0.00125** *(−59.9%)* | **4.7s** *(−62.1%)* | **0.857** *(+30.4%)* | 7/7 |
| `adaptive` | 6,243 *(−13.3%)* | $0.00130 *(−58.4%)* | 4.8s *(−61.1%)* | 0.629 *(−4%)* | 7/7 |
| `static` (hand DAG) | 7,717 *(+7.2%)* | $0.00169 *(−46.0%)* | 6.8s *(−45.2%)* | 0.586 *(−11%)* | 7/7 |
| `sequential` | 7,197 | $0.00313 | 12.3s | 0.657 | 7/7 |
| `parallel` | 8,063 *(+12.0%)* | $0.00375 *(+19.9%)* | 27.8s† *(+125.8%)* | 0.657 | 7/7 |

*† `parallel` hit Groq HTTP 429 rate limits; latency includes backoff.*

### Component Ablation (`analysis/tables/ablation.csv`, mock, cache-isolated)
| Variant | Tokens | Cost | Quality | Notes |
|---|---:|---:|---:|---|
| `full` | 2,271 | $0.00489 | 0.714 | Baseline full optimizer |
| `no-dag` | 2,749 *(+478)* | $0.00534 | 0.800 | DAG optimization saves 478 tokens |
| `no-routing` | 2,273 | $0.00383 | 0.714 | Fixed-tier cheaper on easy tasks |

---

## Complete CLI Reference & Quickstart

```bash
cd 01_dag_code
pip install -e .

# 1. Run all 21 DAG unit, integration, failure, determinism & eval tests
py -m pytest -q

# 2. Verify environment & DAG invariants
py -m cli.main doctor
py -m cli.main verify --json

# 3. Plan & optimize a DAG without executing
py -m cli.main plan --task "Audit auth module for SQL injection" --mode hand --out graph.json
py -m cli.main optimize --graph-path graph.json --out graph_opt.json

# 4. Run end-to-end (mock mode — no API key required)
py -m cli.main run --task "Compare vLLM, SGLang and TensorRT-LLM for LLM inference" --mock --strategy optimized --no-cache

# 5. Profile a saved receipt or run the 6-config counterfactual simulation
py -m cli.main eval <run_id>
py -m cli.main counterfactual

# 6. Run component ablations & cost-quality frontier plot
py -m cli.main ablate
py -m cli.main compare --plot
```

*For macOS/Linux, substitute `python3` for `py`. For live Groq runs, copy `.env.example` to `.env`, set `GROQ_API_KEY`, and pass `--no-mock`.*
