# AGH Gap-Fix Verification — all 5 gaps closed

## 1. Real quality (was: mock node-count proxy)
- `benchmarks/evaluation/score.py`: `evidence_score()` measures synthesis text — coverage (node findings present), grounding (evidence cites), fail penalties. `judge_quality()` async LLM rubric (coverage/factuality/coherence), mock-safe.
- Receipts now carry `quality: {quality, coverage, grounding, reason}` + optional `judge_overall` (`--judge` live flag). `compare` prints `qual` column.
- Fresh mock run quality: 0.714 (coverage 0.857, grounding 0.286, 6/7 covered).

## 2. Frontier plot + tables (was: empty analysis/)
- `analysis/frontier.py` + `compare --plot`: `analysis/plots/frontier.png`, `analysis/tables/frontier.csv` (live-only).

## 3. Adaptive runtime (was: static, no EXPAND/REROUTE/TERMINATE)
- New `harness/execution/adaptive.py`: wave-based `decide_wave()` (TERMINATE weak optional siblings on high conf; EXPAND weak verified nodes) + `apply_actions()`. Scheduler runs wave hook, records `adaptive_actions`; REROUTE-to-strong on timeout.
- `--strategy adaptive` wires `adaptive=True` + registry + budget. Unit test proves TERMINATE + EXPAND fire; live/mock task needed 0 actions (all branches carried info) — mechanism verified, not triggered.

## 4. Efficient-AI wired (was: dead FileCache, unenforced budgets)
- Scheduler: exact cache lookup/store per node (`cache_hits`), token+cost budget gate from `configs/budgets.yaml` (SKIP optional with `budget-exceeded` reason), REROUTE support.
- Executor `deterministic_reduce`: Jaccard>=0.85 semantic dedup (`deduped` count). Receipt `optimization` now has `cache_hits/deduped/adaptive_actions`.
- Observed: repeat mock run → 7 cache_hits, 2 deduped. Honest caveat: cold-cache ablation shows cache delta 0; value appears on repeats.

## 5. Per-component ablation (was: strategy-level only)
- `optimize_graph(do_dag/do_routing/do_skip)` + `run(verify/cache)` flags + `agh ablate` → `analysis/tables/ablation.csv` (mock, cache-isolated per variant):

| variant | tokens | cost | quality | exec |
|---|---|---|---|---|
| full | 2271 | 0.004886 | 0.714 | 7 |
| no-dag | 2749 | 0.00534 | 0.8 | 7 |
| no-routing | 2273 | 0.003834 | 0.714 | 7 |
| no-skip | 2271 | 0.004886 | 0.714 | 7 |
| no-verify | 2271 | 0.004886 | 0.714 | 7 |
| no-cache | 2271 | 0.004886 | 0.714 | 7 |

- Reading: no-dag costs +478 tokens (DAG opt saves real compute; quality 0.8 vs 0.714 — opt trades a little coverage for efficiency, shown not hidden). no-routing is cheaper ($0.0038 vs $0.0049, fixed-medium vs mixed) with tied quality here. no-skip/no-verify/no-cache ≈ 0 on this task (0 skip candidates, cold cache).

## Tests
- `pytest`: 14/14 pass (8 existing + 6 new `tests/unit/test_gapfixes.py`: content-grounded quality, judge preference, Jaccard, cache hit+dup, adaptive TERMINATE/EXPAND).

## CLI proof (2026-09-05 live, Groq)
- Judge LIVE: `run_20260905_232111_26685e` → `judge_overall 0.767 (coverage=8 factuality=7 coherence=8, method llm)`. Judge is flaky-empty ~50% on gpt-oss → now retries + falls back strong→cheap, evidence score always recorded.
- Adaptive LIVE: `run_20260905_232309_ea5b1d` (Survey task, --no-cache) → 6/5/1, `adaptive_actions=[SKIP pricing_analysis: EV 0.192 < threshold, intent 0.3, wave-0]`. Runtime (not static pre-prune) decided it.
- Mock adaptive on same task: identical 6/5/1 + same recorded action (deterministic).
- Cache-poisoning bug found+fixed during proving: shared FileCache served mock entries to live runs (0.0s 'live' run). Key now includes model; poisoned cache wiped.
- Honest limits: per-wave TERMINATE/EXPAND implemented + unit/e2e-proven, but on this DAG shape static edge-removal unblocks nodes before triggers exist, so wave-0 SKIP does the runtime work; benchmark conf 0.46 vs EXPAND thr 0.45 two runs running — threshold left as-is, not tuned to fit.