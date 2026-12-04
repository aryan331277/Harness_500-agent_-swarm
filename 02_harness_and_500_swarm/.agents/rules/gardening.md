# Rule: Code Gardening & Agent Hygiene

## Core Principles
1. **Garden Maintenance**: Keep code clean, typed, documented, and tested.
2. **Atomic Verification**: Always verify changes using `py -m cli.main verify` or `py -m pytest -q`.
3. **Evidence Over Assertion**: Never say "everything works" without attaching verifiable command outputs or run receipts.
4. **Boundary Respect**: Never modify `harness/core/graph.py` or `harness/core/state.py` without checking `ARCHITECTURE_BOUNDARIES.md`.
5. **Rate-Limit Politeness**: Always respect `GroqRateLimiter` and never bypass rate limits.
