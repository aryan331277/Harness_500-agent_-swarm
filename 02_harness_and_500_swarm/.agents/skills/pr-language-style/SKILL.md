---
name: pr-language-style
description: Standard guidelines and templates for writing Pull Request descriptions, titles, changelogs, and verification evidence for adaptive-agent-harness.
---

# PR Language & Review Style Guide

This skill defines the exact format agents and developers must use when writing Pull Request (PR) titles, descriptions, risk analyses, and review comments.

## 1. PR Title Conventions
Follow Conventional Commits:
- `feat(swarm): add sliding-window rate limiter for multi-key pool`
- `fix(scheduler): prevent cascade blocks on partial worker timeout`
- `refactor(optimizer): streamline transitive reduction traversal`
- `test(invariants): add topological cycle and boundary invariant tests`
- `docs(feature-map): update FEAT-05 CLI options and examples`

## 2. Standard PR Description Template
Every PR must adhere to this structured format:

```markdown
### Summary
Brief 2-3 sentence overview of what changed and why.

### Problem / Motivation
What bug, rate limit, or architecture requirement was addressed?

### Key Changes
- **Module/Feature 1**: Description of specific implementation details.
- **Module/Feature 2**: Description of specific implementation details.

### Invariant & Architectural Impact
- [ ] Core DAG rules preserved (no cycle introduction).
- [ ] Budget gates and token limits respected.
- [ ] Backward compatibility maintained with existing CLI flags.

### Verification & Evidence
```powershell
# Command run to verify
py -m cli.main verify --json
```
Output:
```json
{
  "status": "PASSED",
  "pytest_exit_code": 0,
  "invariants_ok": true
}
```

### Risk Assessment
| Risk Level | Potential Side Effect | Mitigation Strategy |
| :--- | :--- | :--- |
| Low / Med / High | Description | How this PR mitigates it |
```
