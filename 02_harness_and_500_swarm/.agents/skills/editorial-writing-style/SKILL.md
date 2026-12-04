---
name: editorial-writing-style
description: General writing and editorial voice guidelines for swarm deliverables, commit messages, docstrings, and technical reports in adaptive-agent-harness.
---

# Editorial Writing Style Guide

This skill guides agents when drafting docstrings, commits, final swarm deliverables (Editorial desk), executive reports, and architectural documentation.

## 1. Core Voice Tenets

1. **High Information Density**:
   - Cut fluff, preamble, and conversational filler ("Sure, here is...", "As an AI...").
   - Lead directly with facts, metrics, and conclusions.

2. **Active Voice & Technical Precision**:
   - Prefer: *"The scheduler dispatches 180 micro-agents across 5 departments"* over *"180 micro-agents are being dispatched by the scheduler"*.
   - Use precise technical terminology (e.g., "sliding-window token bucket", "transitive reduction", "topological sort").

3. **Grounded & Cited Claims**:
   - In deliverable reports and findings, every claim must reference its source node or URL (e.g. `[Node: research_pricing_cursor]`).
   - If data is missing or ambiguous, explicitly tag it as `[Data Gap]` rather than guessing or hallucinating.

4. **Structured Layouts**:
   - Use tables for multi-dimensional comparisons (Pricing, Benchmark, Autonomy).
   - Use alerts (`> [!NOTE]`, `> [!IMPORTANT]`) sparingly and only for high-signal architectural constraints.
   - Use code blocks with exact language specifiers.

## 2. Commit Message Voice
Format: `<type>(<scope>): <imperative verb> <brief subject>`
- Examples:
  - `feat(client): implement GroqRateLimiter sliding window`
  - `fix(routing): map cheap tier to gpt-oss-20b`
  - `docs(feature-map): add FEAT-10 agent health verification`
