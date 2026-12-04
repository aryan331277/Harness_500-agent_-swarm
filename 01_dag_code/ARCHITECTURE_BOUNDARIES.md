# ARCHITECTURE BOUNDARIES — Adaptive Agent Harness (AGH)

This document establishes the **architectural contracts and boundaries** for AI agents operating in this repository. It clearly defines what agents **MAY** modify, what they **MAY EXTEND**, and what is **STRICTLY PROTECTED**.

---

## 1. Architectural Tiers

```
┌────────────────────────────────────────────────────────┐
│ TIER 0: PROTECTED CORE (INVARIANTS - DO NOT MODIFY)    │
│  harness/core/graph.py, harness/core/state.py          │
├────────────────────────────────────────────────────────┤
│ TIER 1: GATEKEEPERS & SCHEMAS (CAUTION)                │
│  harness/models/client.py, configs/models.yaml         │
│  configs/budgets.yaml                                  │
├────────────────────────────────────────────────────────┤
│ TIER 2: EXTENSIBLE DOMAIN (SAFE TO MODIFY & EXTEND)    │
│  workloads/*, harness/planning/*, harness/execution/*  │
│  tests/*, cli/*, analysis/*                            │
├────────────────────────────────────────────────────────┤
│ TIER 3: EPHEMERAL RUNTIME (NEVER COMMIT TO GIT)        │
│  runs/*.json, .cache/*, temp*                          │
└────────────────────────────────────────────────────────┘
```

---

## 2. Tier 0: Protected Core (Do NOT Touch)

These modules define the fundamental mathematical and state invariants of the harness. Modifications risk destabilizing all downstream pipelines.

- **`harness/core/graph.py`**:
  - *Invariant*: Directed Acyclic Graph (DAG) enforcement.
  - *Rule*: Never bypass cycle detection (`networkx.is_directed_acyclic_graph`).
  - *Rule*: Never alter the `topological_sort` or `critical_path` algorithms without explicit approval.
- **`harness/core/state.py`**:
  - *Invariant*: Monotonic state transitions for nodes (`PENDING -> READY -> RUNNING -> SUCCESS | FAILED | BLOCKED | TIMEOUT`).
  - *Rule*: Never introduce non-terminal states that create infinite scheduler loops.
- **`harness/core/node.py`**:
  - *Invariant*: Strict Pydantic node schema (`id`, `dependencies`, `task_type`, `estimated_difficulty`, `provides`, `requires`).

---

## 3. Tier 1: Gatekeepers & Schemas (High Caution)

- **`harness/models/client.py` (`GroqRateLimiter`)**:
  - *Rule*: Must never remove sliding-window RPM tracking or cooldown failover. Bypassing rate limits triggers HTTP 429 and disrupts multi-agent swarms.
- **`configs/budgets.yaml`**:
  - *Rule*: Default budget limits prevent runaway token and financial spend. Modifications must preserve `max_tokens` and `max_cost_usd` schema.

---

## 4. Tier 2: Extensible Domain (Safe to Modify)

Agents are encouraged to build and innovate in these areas:
- **`workloads/`**: Create new YAML/JSON workflow definitions for security audits, investment research, coding benchmarks, and market analysis.
- **`harness/planning/`**: Add new swarm planners, org-chart department roles, prompt templates, and decomposition strategies.
- **`harness/execution/`**: Add specialized desk agents, tools, adapters, and synthesis formatters.
- **`tests/`**: Add unit, integration, and performance regression tests.

---

## 5. Tier 3: Ephemeral Runtime (Do Not Commit)

- Files in `runs/*.json` are generated dynamically by runs.
- Do not commit execution receipts or scratch logs to git unless requested as benchmark snapshots.
