# FEATURE MAP — Adaptive Agent Harness (AGH)

This feature map provides a comprehensive overview of all capabilities in the Adaptive Agent Harness, their interfaces, access methods, and operational contracts for agents and developers.

---

## 1. Feature Directory

| Feature ID | Feature Name | Primary CLI Access | Core Modules | Output Artifacts |
| :--- | :--- | :--- | :--- | :--- |
| `FEAT-01` | **Org Chart Swarm** | `run --mode team --agents <N>` | [org_chart_planner.py](file:///c:/Users/USER/adaptive-agent-harness/harness/planning/org_chart_planner.py) | Deliverables Bundle, Standup Reports |
| `FEAT-02` | **Workflow DAG Planning** | `run --workflow <path>` | [workflow_loader.py](file:///c:/Users/USER/adaptive-agent-harness/harness/planning/workflow_loader.py) | Validated AGHGraph |
| `FEAT-03` | **LLM Dynamic Planning** | `plan --mode llm --task "..."` | [llm_planner.py](file:///c:/Users/USER/adaptive-agent-harness/harness/planning/llm_planner.py) | `graph.json` |
| `FEAT-04` | **DAG Optimization & Routing** | `optimize --graph-path <path>` | [optimizer.py](file:///c:/Users/USER/adaptive-agent-harness/harness/optimization/optimizer.py), [routing.py](file:///c:/Users/USER/adaptive-agent-harness/harness/optimization/routing.py) | `graph_opt.json` |
| `FEAT-05` | **Multi-Key Rate Limiter** | Environment `GROQ_API_KEYS` | [client.py](file:///c:/Users/USER/adaptive-agent-harness/harness/models/client.py) | Zero-429 Load-Balanced API Calls |
| `FEAT-06` | **Adaptive Execution Engine** | `run --strategy adaptive` | [scheduler.py](file:///c:/Users/USER/adaptive-agent-harness/harness/execution/scheduler.py) | Run Receipt in `runs/` |
| `FEAT-07` | **Verification & QA Bounce-Back** | Integrated in QA desk / `--verify` | [verifier.py](file:///c:/Users/USER/adaptive-agent-harness/harness/verification/verifier.py) | QA Verification Scores & Critiques |
| `FEAT-08` | **Budget & Cache Gates** | `--cache / --budget` | [cache.py](file:///c:/Users/USER/adaptive-agent-harness/harness/cache/cache.py), [budgets.yaml](file:///c:/Users/USER/adaptive-agent-harness/configs/budgets.yaml) | Token / Cost Savings |
| `FEAT-09` | **Ablation & Benchmarking** | `ablate`, `benchmark`, `compare` | [cli/main.py](file:///c:/Users/USER/adaptive-agent-harness/cli/main.py) | `ablation.csv`, Pareto Plots |
| `FEAT-10` | **Agent Health & Verification** | `verify`, `doctor`, `map` | [cli/main.py](file:///c:/Users/USER/adaptive-agent-harness/cli/main.py) | Health Reports, JSON Map |

---

## 2. Detailed Specifications

### FEAT-01: Org Chart Swarm (300 Agents in 5 Departments)
- **Description**: Emulates a complete AI development organization structured into 5 departments: Research, Data, QA, Build, and Editorial.
- **How to invoke**:
  ```powershell
  # Mock swarm execution (instant verification)
  py -m cli.main run --task "Audit top 100 AI code tools" --mode team --mock --agents 180

  # Live Groq swarm execution (real multi-agent fan-out)
  py -m cli.main run --task "Audit top AI code tools" --mode team --no-mock --agents 180 --max-parallel 5
  ```
- **Inputs**: Task/Goal string, `--agents` (total headcount, 50–300), Groq API keys.
- **Outputs**:
  - `deliverables.full_bundle`: Ranked report, structured tables, and presentation narrative.
  - `standups`: 5 department status lines ("span of control").
  - `runs/run_*.json`: Full execution receipt.

---

### FEAT-04: DAG Optimization & Model Routing
- **Description**: Takes a raw task graph and optimizes it:
  1. Removes redundant transitive edges.
  2. Resolves optimal model tier (`cheap`, `medium`, `strong` / `cheap_real`, `strong_real`) using cost-latency-quality objective:
     $$\min \alpha \cdot \text{Cost} + \beta \cdot \text{Latency} + \gamma \cdot \text{QualityLoss}$$
  3. Pre-prunes low expected-value optional nodes.
- **How to invoke**:
  ```powershell
  py -m cli.main optimize --graph-path graph.json --out graph_opt.json
  ```

---

### FEAT-05: Multi-Key Groq Rate Limiter
- **Description**: Proactive sliding-window rate limiter preventing HTTP 429 errors.
  - Dynamically load balances across all keys provided in `GROQ_API_KEYS`.
  - Enforces 25 RPM per key ceiling with sliding 60-second window.
  - Inspects `x-ratelimit-remaining-requests` headers and applies proactive cooldowns.
- **Configuration**:
  - `GROQ_API_KEYS`: Comma-separated keys in `.env`.
  - `GROQ_RPM_PER_KEY`: Configurable requests per minute limit (default: 25).

---

### FEAT-10: Agent Health, Verification, and Pre-flight
- **Description**: Deterministic tools for agents to inspect the codebase and verify modifications before submitting.
- **How to invoke**:
  ```powershell
  # Check environment, dependencies, and API pool
  py -m cli.main doctor

  # Run full automated test & invariant verification suite
  py -m cli.main verify

  # Emit machine-readable verification JSON
  py -m cli.main verify --json-out

  # Dump feature map to stdout
  py -m cli.main map --format json
  ```
