---
name: codebase-verification
description: Standard operating procedure for verifying changes, graph invariants, rate limits, and test coverage before submitting PRs or claiming completion.
---

# Codebase Verification Skill

Use this skill whenever verifying new code, running regressions, or preparing work for delivery in the `adaptive-agent-harness` codebase.

## 1. When to Activate
- Prior to declaring any agent task or subtask finished.
- After modifying graph schemas, optimization policies, client rate limits, or CLI commands.
- Before committing code or opening a PR.

## 2. Verification Steps

### Step 1: Pre-Flight Environment Doctor
Run the automated environment and configuration diagnostic:
```powershell
py -m cli.main doctor
```
Ensure that status is `HEALTHY` and all configuration files (`models.yaml`, `budgets.yaml`, `FEATURE_MAP.json`) exist.

### Step 2: Automated Invariant & Test Suite
Run the test suite and topological invariant checks:
```powershell
py -m cli.main verify --json
```
Verify that:
- `pytest_exit_code` is `0`
- `invariants_ok` is `true`
- `invariant_errors` is empty `[]`

### Step 3: Fast Unit Test Check
Run pytest directly with quiet mode:
```powershell
py -m pytest -q
```
All 22+ tests must pass.

### Step 4: Clean Campsite Verification
Ensure no temporary artifacts or debug files were left behind:
```powershell
git status --short
```
Reject untracked scratch files (`temp.py`, `dump.json`, etc.).
