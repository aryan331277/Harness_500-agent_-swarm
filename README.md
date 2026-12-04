# Codebase Organization & Architecture Guide

To keep the repository easy to navigate without overwhelming readers, the codebase is organized into two self-contained, verbatim copies alongside the active root workspace.

---

## How the Two Parts Relate

**[`02_harness_and_500_swarm/`](./02_harness_and_500_swarm/README.md) is built directly on the principles of [`01_dag_code/`](./01_dag_code/README.md) combined with strict agent governance and verification rules:**

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ LAYER 2: 500-AGENT SWARM & GOVERNANCE (02_harness_and_500_swarm/)            │
│  • Org-Chart 5-Department Lead Planner (Research, Data, Build, QA, Editorial)│
│  • 500-Agent Relay Orchestrator (scripts/run_autonomous_swarm.py)            │
│  • Disk-Checkpointed Stage Serialization (swarm_runs/) & --resume            │
│  • Principle 1 Zero-Mock AST Gate & Repair Loop (scripts/verify_stage.py)    │
│  • Multi-Key Sliding-Window Rate Limiter (harness/models/client.py)          │
│  • Generated 110-File AstroGrid Platform (build_output/)                     │
├──────────────────────────────────────────────────────────────────────────────┤
│ LAYER 1: CORE DAG ENGINE & OPTIMIZER (01_dag_code/)                          │
│  • Compiler-Style DAG Optimizer (Fake-Edge Removal + Transitive Reduction)   │
│  • Cost-Aware Model Routing (α·cost + β·latency + γ·quality_loss)            │
│  • Expected-Value Pruning & Adaptive Wave Scheduler (SKIP/TERMINATE/EXPAND)  │
│  • Fresh-Context Verifier, Deterministic Reducer & Jaccard-0.85 File Cache   │
│  • 6-Axis Execution Profiler & Counterfactual Simulator (evals/)             │
├──────────────────────────────────────────────────────────────────────────────┤
│ LAYER 0: PROTECTED INVARIANTS & AGENT RULES                                  │
│  • AGHGraph DAG Cycle Rejection & Monotonic NodeStatus (harness/core/)       │
│  • AGENTS.md & ARCHITECTURE_BOUNDARIES.md (Tier 0–3 Contracts)               │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## Side-by-Side Comparison

| Dimension | [`01_dag_code/`](./01_dag_code/README.md) *(93 files + README)* | [`02_harness_and_500_swarm/`](./02_harness_and_500_swarm/README.md) *(290 files + README)* |
|---|---|---|
| **Primary Focus** | Compiler-style DAG execution optimizer & counterfactual evaluator | Full AGH engine + 500-agent autonomous software engineering swarm |
| **Planning** | `decomposer.py`, `llm_planner.py`, `workflow_loader.py` | All DAG planners + `org_chart_planner.py` (5-department fan-out) |
| **Execution** | Wave-based async DAG scheduler + adaptive runtime hooks | Same DAG scheduler + 500-agent sequential/parallel stage relay (`scripts/run_autonomous_swarm.py`) |
| **Verification** | Fresh-context semantic verifier (`harness/verification/`) | Semantic verifier + Principle 1 AST zero-mock gate & targeted repair (`scripts/verify_stage.py`) |
| **Observability & Evals** | `tracer.py`, `receipt.py`, `evals/{profiler,counterfactual}.py` | All DAG evals + `evals/swarm_eval.py` (`swarm_live.log` profiler) |
| **Target Artifacts** | Execution receipts (`runs/*.json`), ablation & frontier tables | Full 110-file **AstroGrid** codebase (`build_output/`) + `swarm_runs/` checkpoints |
| **Standalone Tests** | `21 passed` (`py -m pytest -q`) | `33 passed` (`py -m pytest -q` & `py scripts/agent_preflight.py`) |

---

## Verified Results

### 1. Core DAG Execution Optimizer (`01_dag_code/`)
Measured on live Groq multi-model workloads (`openai/gpt-oss-20b` cheap / `openai/gpt-oss-120b` strong, Task A: *Compare vLLM, SGLang and TensorRT-LLM for LLM inference*):

| Comparison | Tokens | Cost | Latency | Quality |
|---|---:|---:|---:|---:|
| **Optimized vs Sequential Baseline** | **−16.7%** (`7,197 → 5,998`) | **−59.9%** (`$0.00313 → $0.00125`) | **−62.1%** (`12.3s → 4.7s`) | **+30.4%** (`0.657 → 0.857`) |
| **Optimized vs Hand-Designed Static DAG** | **−22.3%** (`7,717 → 5,998`) | **−25.7%** (`$0.00169 → $0.00125`) | **−30.8%** (`6.8s → 4.7s`) | **+46.2%** (`0.586 → 0.857`) |

- **Graph Reduction**: Cut naive dependency chains from `5` edges down to `2` edges via contract-overlap fake-edge removal + transitive reduction.
- **6-Axis Counterfactual Simulation** (`py -m cli.main counterfactual`):
  Compares `sequential`, `original`, `increased_parallelism`, `reduced_agents`, `alt_routing`, and `alt_decomposition` across `p50`/`p95`/`p99` latency, wall time, tokens, cost per successful task, quality retention, critical-path length, and Pareto frontier:

| Config | P50 (ms) | P95 (ms) | Wall (ms) | Tokens | Cost/Success | Quality | Retention | CP Hops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `sequential` | 0.0 | 0.1 | 1.5 | 2849 | $0.000593 | 0.686 | 1.028 | 2 |
| `original` | 0.0 | 0.1 | 0.5 | 2185 | $0.000823 | 0.667 | 1.000 | 1 |
| `increased_parallelism` | 0.0 | 0.1 | 0.5 | 2185 | $0.000823 | 0.667 | 1.000 | 1 |
| `reduced_agents` | 0.0 | 0.1 | 0.6 | 2185 | $0.000823 | 0.667 | 1.000 | 1 |
| `alt_routing` *(Best Balance & Cheapest)* | 0.0 | 0.1 | 0.9 | 2185 | $0.000512 | 0.667 | 1.000 | 2 |
| `alt_decomposition` *(Highest Quality)* | 0.0 | 0.1 | 1.2 | 2640 | $0.000943 | 0.850 | 1.274 | 3 |

### 2. Full Harness & 500-Agent Swarm (`02_harness_and_500_swarm/`)
- **End-to-End Autonomous Generation (`build_output/`)**: Generated the **110-file AstroGrid** Multi-Messenger Astrophysics platform (`25` physics engines, `15` Pydantic models, `15` FastAPI routers, `15` services, `10` React/Canvas views, `24` zero-mock unit tests + gateway & smoke tests).
- **500-Agent Live Swarm Profiling** (`py -m evals.swarm_eval` on `swarm_live.log`):
  - **Logged Agent Steps**: `362` (`275,184` total tokens) across `Team Lead`, `Department Head`, `Research Desk`, `Data Desk`, and `Build Desk`
  - **Latency Distribution**: `min = 5,192.5 ms`, `p50 = 705,865.6 ms`, `p95 = 2,896,403.9 ms`, `p99 = 4,316,229.8 ms`, `max = 4,899,744.1 ms`
  - **Fastest Agent**: `002_Research-Department-Head` (`5,192.5 ms`)
  - **Critical-Path Bottleneck**: `286_Build-Agent-019` (`4,899,744.1 ms`, `supernova_arnett_model.py`)
- **Pre-Flight Trust Verification** (`py scripts/agent_preflight.py`): Environment Doctor, Feature Map Sync, `cli.main verify --json`, and `33/33` tests **PASSED**.

---

## Setup & Running Locally

Both folders are completely self-contained and runnable on Windows (`py`), macOS, or Linux (`python3`):

```bash
# Install dependencies from pyproject.toml
pip install -e .

# Option A: Run inside the Core DAG Engine
cd 01_dag_code
py -m pytest -q
py -m cli.main run --task "Compare vLLM, SGLang and TensorRT-LLM for LLM inference" --mock --strategy optimized
py -m cli.main counterfactual

# Option B: Run inside the Full Harness & 500-Agent Swarm
cd 02_harness_and_500_swarm
py scripts/agent_preflight.py
py -m cli.main run --task "Map 150 AI developer tools" --mode team --agents 500 --mock --strategy optimized
py -m evals.swarm_eval
```

- **Zero-Key Mock Mode**: All unit tests, counterfactuals, ablations, and `--mock` CLI runs work with zero API keys.
- **Live Execution**: Copy `.env.example` to `.env` and populate `GROQ_API_KEY` / `GROQ_API_KEYS` (and `GITHUB_TOKEN` for GitHub automation). `.env` and `.env.backup` are excluded from both folders.
