# Adaptive Agent Harness — 6-Capability Agent Analysis

**Task:** `Compare vLLM, SGLang and TensorRT-LLM for LLM inference`  
**Mode:** `mock`

## 1. Critical-Path Analysis
- **Critical Path:** `research_overview -> research_vllm` (2 hops, `0.3 ms`)
- **Bottleneck Agent:** `research_overview` (`0.2 ms`, `66.7%` of critical path)

## 2. Agent-Level Profiling
- **Executed Agents:** `6` | **Total Node Time:** `0.4 ms`
- **Percentiles:** `mean=0.07 ms`, `p50=0.0 ms`, `p95=0.2 ms`, `p99=0.2 ms`, `max=0.2 ms`

| Agent | Status | Latency (ms) | Share (%) | Tokens | Cost (USD) | Model |
|---|---|---:|---:|---:|---:|---|
| `research_overview` | SUCCESS | 0.20 | 50.0% | 221 | $0.000037 | `mock-cheap` |
| `research_vllm` | SUCCESS | 0.10 | 25.0% | 316 | $0.000048 | `mock-cheap` |
| `research_sglang` | SUCCESS | 0.10 | 25.0% | 204 | $0.000034 | `mock-cheap` |
| `research_tensorrt_llm` | SUCCESS | 0.00 | 0.0% | 208 | $0.000035 | `mock-cheap` |
| `pricing_analysis` | SKIPPED | 0.00 | 0.0% | 0 | $0.000000 | `mock-cheap` |
| `benchmark_analysis` | SUCCESS | 0.00 | 0.0% | 206 | $0.000976 | `mock-strong` |
| `synthesis` | SUCCESS | 0.00 | 0.0% | 316 | $0.001308 | `mock-strong` |

## 3. Communication Overhead
- **Total Handoff Delay:** `2.1 ms` (mean `1.05 ms`, max `1.1 ms`)
- **Orchestration Overhead (`wall - critical_path`):** `1.4 ms` (`82.4%` of wall time)
- **Context Transfer Tokens:** `294` tokens passed downstream

## 4. Concurrency Analysis
- **Peak Concurrency:** `2` / `4` configured
- **Mean Concurrency:** `0.25` (`6.2%` utilization)
- **Parallel Speedup:** `0.24x` | **Actually Parallel:** `False`

## 5. Cost-Latency Tradeoffs
- **Pareto Frontier:** `sequential`, `original`, `increased_parallelism`, `alt_routing`, `alt_decomposition`
- **Best Balance:** `alt_routing` | **Cheapest:** `alt_routing` | **Fastest:** `original` | **Highest Quality:** `alt_decomposition`

## 6. Counterfactual Simulation

| Config | P50 (ms) | P95 (ms) | P99 (ms) | Wall (ms) | Tokens | Cost/Success | Quality | Retention | CP Hops | CP (ms) | Peak Conc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `sequential` | 0.0 | 0.1 | 0.1 | 1.0 | 2849 | $0.000593 | 0.686 | 1.028 | 1 | 0.1 | 1 |
| `original` | 0.0 | 0.1 | 0.1 | 0.6 | 2185 | $0.000823 | 0.667 | 1.000 | 1 | 0.1 | 2 |
| `increased_parallelism` | 0.0 | 0.1 | 0.1 | 0.6 | 2185 | $0.000823 | 0.667 | 1.000 | 1 | 0.1 | 2 |
| `reduced_agents` | 0.0 | 0.1 | 0.1 | 0.9 | 2185 | $0.000823 | 0.667 | 1.000 | 1 | 0.1 | 1 |
| `alt_routing` | 0.0 | 0.1 | 0.1 | 0.9 | 2185 | $0.000512 | 0.667 | 1.000 | 1 | 0.1 | 2 |
| `alt_decomposition` | 0.0 | 0.1 | 0.1 | 1.3 | 2640 | $0.000943 | 0.850 | 1.274 | 3 | 0.3 | 1 |
