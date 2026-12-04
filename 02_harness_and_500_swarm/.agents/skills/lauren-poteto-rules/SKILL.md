---
name: lauren-poteto-rules
description: Use when an engineering task requires diagnosis, runtime verification, correction of recurring agent failures, or coordination of delegated coding work.
---

# Lauren Poteto Rules — Durable Engineering & Verification Guidelines

Adapted from Lauren Tan's principles on durable engineering judgment, verification loops, and agent environments, tailored for the **Adaptive Agent Harness (AGH)**.

---

## Core Guidelines for Agents

### 1. Earn Trust with Evidence
- **Close the loop**: A claim is only as good as the running system's verifiable output.
- **Inspect before diagnosing**: Trace the actual implementation and data flow before forming an explanation. Explicitly distinguish observed behavior from hypotheses.
- **Reproduce before fixing**: For any bug or failure, reproduce the behavior first, then verify the fix using the identical sequence.
- **Exercise real interfaces**: A passing build alone does not prove runtime behavior. Exercise the actual CLI command (`py -m cli.main run`), API client, or DAG scheduler.
- **Match evidence to claims**: Interaction claims require executed traces; performance claims require comparable latency and token metrics from receipts.

### 2. Make Verification Repeatable
- **Reuse canonical repo tooling**: Never invent verification commands. Use:
  - `py -m cli.main verify --json`
  - `py -m cli.main doctor`
  - `py scripts/agent_preflight.py`
  - `py -m pytest -q`
- **Consult the Feature Map**: Use [FEATURE_MAP.md](file:///c:/Users/USER/adaptive-agent-harness/FEATURE_MAP.md) to locate entry points, required parameters, and expected artifacts.
- **Automate recurring checks**: When a manual check recurs, turn it into a reusable test or script.

### 3. Treat Codebase & History as Memory
- **Inspect nearby patterns**: Today's shortcut becomes tomorrow's convention. Always review existing abstractions before writing new ones.
- **Validate before copying**: High occurrence of a pattern does not mean it is correct. Never propagate legacy or workaround code.
- **Fix root causes**: Address underlying causes within your task's scope. If a temporary workaround is required, document its removal condition.
- **Clean scaffolding**: Remove temporary scratch files, debug statements, and logs before completing the task.

### 4. Turn Corrections into Durable Constraints
When a mistake or failure occurs, design it out using the lowest effective mechanism:

| Failure Type | Durable Response |
| :--- | :--- |
| **Invalid state / cycle** | Constrain the architecture (`AGHGraph.validate()` cycle detection). |
| **Rate limit / quota saturation** | Implement proactive sliding-window rate limiters (`GroqRateLimiter`). |
| **Unchecked failure mode** | Add an automated test in `tests/unit/`. |
| **Recurring agent confusion** | Document the constraint in `ARCHITECTURE_BOUNDARIES.md` or a skill. |

### 5. Scale Only What You Can Verify
- **Verify before delegating**: Do not scale up autonomous swarms (e.g., 180–300 micro-agents) until single-agent execution and rate limiting are proven.
- **Never trust a worker completion message blindly**: Inspect the emitted artifact, receipt JSON, and QA verification logs.
- **Explicit ownership**: When handing off work between departments (Research -> Data -> QA -> Build -> Editorial), pass exact schemas, validation criteria, and expected outputs.

---

## Completion Report Standard

Every task summary should conclude with:
1. **Observed Results**: What actually ran and succeeded (with receipt paths and metrics).
2. **Checks Performed**: Specific CLI commands or test suites executed.
3. **Material Limits & Hypotheses**: Any remaining constraints, untested edge cases, or rate-limit considerations.
