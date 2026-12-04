# Codebase Organization Guide

To keep the repository easy to navigate without overwhelming readers, the project is organized into two self-contained, verbatim copies alongside the active root workspace:

| Folder | Scope | What's Inside | Tests |
|---|---|---|---|
| [`01_dag_code/`](./01_dag_code/README.md) | **Core DAG Engine & Optimizer** *(93 copied files + docs)* | `harness/{core,optimization,planning,execution,cache,verification,models,observability}`, `cli/`, `configs/`, `workloads/`, `benchmarks/`, `analysis/`, `experiments/`, `evals/`, `tests/` | `21 passed` (`py -m pytest -q`) |
| [`02_harness_and_500_swarm/`](./02_harness_and_500_swarm/README.md) | **Full Harness, 500-Agent Swarm & Generated Platform** *(289 copied files + docs)* | Full `harness/` (incl. `org_chart_planner.py`, `github_tool.py`), `scripts/` (`run_autonomous_swarm.py`, `verify_stage.py`, `agent_preflight.py`), `build_output/` (110-file AstroGrid app), `swarm_runs/`, `swarm_live.log`, `runs/`, `evals/` (incl. `swarm_eval.py`), `.agents/`, `AGENTS.md`, `tests/` | `33 passed` (`py -m pytest -q`) |

### Notes
- **Verbatim Copy**: All source files in both folders are direct copies (`shutil.copy2`) of the original codebase—nothing was rewritten or stripped of existing logic.
- **Secret Isolation**: `.env` and `.env.backup` are intentionally excluded from both folders; only `.env.example` placeholder templates are copied.
- **Standalone Execution**: Both `01_dag_code/` and `02_harness_and_500_swarm/` run independently with `py -m pytest -q` and `py -m cli.main ...`.
