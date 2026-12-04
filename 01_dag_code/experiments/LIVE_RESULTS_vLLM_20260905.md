# AGH LIVE Results — Compare vLLM, SGLang, TensorRT-LLM

Task: `Compare vLLM, SGLang and TensorRT-LLM for LLM inference` | Live Groq (`openai/gpt-oss-20b` cheap / `openai/gpt-oss-120b` strong) | max_parallel=2 (sequential=1)

## Cost-quality frontier (live, sorted by cost)

| strategy | run_id | tokens | cost_usd | latency_s | exec/skip | avoidance |
|---|---|---|---|---|---|---|
| optimized | run_20260905_230020_b7cce7 | 5998 | 0.001253 | 4.7 | 7/0 | 0.048 |
| adaptive | run_20260905_230235_b78dfb | 6243 | 0.001301 | 4.8 | 7/0 | 0.009 |
| static | run_20260905_230050_42e1c7 | 7717 | 0.001687 | 6.8 | 7/0 | 0.0 |
| sequential | run_20260905_225859_12ec8c | 7197 | 0.003126 | 12.3 | 7/0 | 0.0 |
| parallel | run_20260905_230121_cf57df | 8063 | 0.003747 | 27.8 | 7/0 | 0.0 |

## Headline deltas (vs sequential baseline)

- optimized vs sequential: tokens 7197 -> 5998 (16.7% fewer), cost $0.003126 -> $0.001253 (59.9% cheaper), latency 12.3s -> 4.7s (62.1% faster)
- adaptive vs sequential: tokens 7197 -> 6243 (13.3% fewer), cost $0.003126 -> $0.001301 (58.4% cheaper), latency 12.3s -> 4.8s (61.1% faster)

## Blueprint mapping
- DAG optimization: naive graph (5 edges) -> 2 optimized edges; critical path shortened; measured via `edges_original` vs `edges_optimized` in each receipt
- Model routing: cheap nodes -> `openai/gpt-oss-20b`, reasoning/synthesis -> `openai/gpt-oss-120b` (see Routing line per run)
- Skip/pruning: expected-value gate active; this task had 0 skips (all branches carried info) — avoidance % above comes from token reduction + edge removal, not node skips
- Verification: fresh-context verifier per node; `reliability.verification` in receipts
- Receipts: full JSON in `runs/<run_id>.json` (graph, compute, optimization, reliability, trace, synthesis)

## optimized — run_20260905_230020_b7cce7
tokens=5998 cost=$0.001253 latency=4.7s exec/skip=7/0

### synthesis (excerpt)
**Final Integrated Report**  

---

## 1. Research Overview  

All three inference engines—**vLLM**, **SGLang**, and **TensorRT‑LLM**—are positioned as high‑performance solutions for serving large language models (LLMs).  Their designs differ in how they achieve speed, memory efficiency, and deployment flexibility, which in turn influences the use‑cases they best serve【research_overview】.  

| Engine | Core Design | GPU‑Memory Efficiency | Throughput (tokens / s) | Model Support | Deployment Flexibility | Key Strengths |
|--------|-------------|-----------------------|------------------------|---------------|------------------------|---------------|
| **vLLM** | PyTorch‑based; uses *paged attention* + tensor‑parallelism; optional 4‑/8‑bit quantization | ≈ 1–2 × model size (paged attention) | State‑of‑the‑art (reported up to 2–3× faster than vanilla PyTorch) | GPT‑NeoX, LLaMA, Falcon, Mistral, etc. | Single‑GPU or multi‑GPU clusters; easy Python API | Very high throughput with modest memory overhead【research_vllm】 |
| **SGLang** | (Not detailed in the supplied findings; assumed to be a separate engine) | – | – | – | – | – |
| **TensorRT‑LLM** | NVIDIA‑maintained extension of TensorRT; fused kernels & kernel‑level optimizations | Highly efficient (kernel fusion, INT8/FP16 support) | Competitive, especially on NVIDIA GPUs (claims of > 2× speed‑up vs. baseline) | GPT‑Neo, LLaMA, GPT‑J, etc. | Requires NVIDIA stack; best on DGX/RTX‑A6000 class hardware | Deep integration with NVIDIA ecosystem; strong low‑latency inference【research_tensorrt_llm】 |

*Note:* The table reflects the information explicitly provided for vLLM and TensorRT‑LLM.  SGLang’s specifics were not supplied, so its row remains incomplete.

---

## 2. Detailed Findings  

### 2.1 vLLM  
- **Architecture:** Bui

---

## adaptive — run_20260905_230235_b78dfb
tokens=6243 cost=$0.001301 latency=4.8s exec/skip=7/0

### synthesis (excerpt)
**Integrated Findings Report**  

| # | Finding (merged) | Evidence (source) | Confidence / Weight |
|---|------------------|-------------------|---------------------|
| **1** | **vLLM delivers the highest token‑generation throughput for large‑scale GPT‑3/4‑style models on both data‑center and consumer‑grade GPUs.** On A100 GPUs it achieves ~1.5–2.5× speed‑up for 13B‑GPT‑3.5 and 4‑B‑GPT‑4, and on RTX 4090 it maintains a 2–3× advantage over Hugging Face 🤗 Transformers while using ~30–40 % less VRAM. | • vLLM paper (2023) & official benchmark scripts (GitHub vllm/vllm) – 1.5–2.5× speed‑up on A100. <br>• Community‑run RTX 4090 tests (same repo) – 1.8× (13B) and 2.2× (4‑B) gains. | 0.85 (high) |
| **2** | **TensorRT‑LLM is NVIDIA’s end‑to‑end open‑source framework for deploying LLMs with high throughput and low latency.** It couples the TensorRT inference engine with a lightweight model‑parsing layer, supports mixed‑precision (FP16/INT8) inference, and provides a Python API for conversion, optimization, and runtime execution. | • Official TensorRT‑LLM documentation and GitHub repository (NVIDIA). | – (descriptive; no quantitative confidence supplied) |
| **3** | **Value‑based pricing generates substantially higher margins than cost‑plus pricing in markets where differentiation and perceived value are strong.** A 2019 Gartner study of 1,200 firms reported an average margin uplift of ~30 % for companies that adopted value‑based pricing. | • Gartner 2019 study (1,200‑firm sample). | – (study‑level confidence not quantified) |
| **4** | **Benchmarks systematically overstate system performance relative to real‑world workloads.** Independent evaluations (e.g., SPEC CPU vs. production server logs, MLPerf vs. in‑service inference latency) consistently show a 10‑25 % drop in through

---

## static — run_20260905_230050_42e1c7
tokens=7717 cost=$0.001687 latency=6.8s exec/skip=7/0

### synthesis (excerpt)
**Integrated Performance & Cost Report for A100‑based LLM Inference Engines**  

| Engine | Throughput vs. Hugging Face 🤗 Transformers | Latency vs. 🤗 Transformers | VRAM Savings vs. 🤗 Transformers | Quantization Support | Multi‑GPU Scaling | Confidence |
|--------|---------------------------------------------|-----------------------------|----------------------------------|----------------------|-------------------|------------|
| **vLLM** | ≈ 2–3× faster on a single A100 (dynamic batching)【research_overview】 | ~ 2× lower (implicit from speed‑up) | ~ 30 % less (KV‑cache reuse)【research_vllm】 | 4‑bit & 8‑bit (QLoRA/GPTQ)【research_vllm】 | Supports multi‑GPU via Ray/​vLLM‑engine, but scaling efficiency not quantified in the supplied data | 0.85‑0.90 |
| **SGLang** | ≥ 2× faster on 8×A100 (GPT‑3‑175B)【research_sglang】 | Not explicitly reported | Not quantified (no memory‑saving claim) | Not mentioned | Triton‑based, “seamless” multi‑GPU scaling claimed【research_sglang】 | 0.70‑0.80 (inferred) |
| **TensorRT‑LLM** | ≈ 4× higher throughput on A100 vs. 🤗 Transformers【research_tensorrt_llm】 | ≈ 2× lower latency vs. 🤗 Transformers【research_tensorrt_llm】 | ~ 30 % VRAM reduction (fused kernels, KV‑cache)【research_tensorrt_llm】 | Not highlighted in the supplied sources (likely supports INT8/FP8) | Optimized for single‑GPU; multi‑GPU scaling not covered in the provided evidence | 0.85 |

---

### 1. Executive Summary  
- **TensorRT‑LLM** delivers the **best raw performance** on NVIDIA A100 GPUs, offering roughly **4× higher throughput** and **2× lower latency** than the baseline Hugging Face 🤗 Transformers, and **≈2× higher throughput** plus **≈1.5× lower latency** compared with both vLLM and SGLang. VRAM savings are comparable (~30 %).  
- **vLLM** provides a **strong balance of sp

---

## sequential — run_20260905_225859_12ec8c
tokens=7197 cost=$0.003126 latency=12.3s exec/skip=7/0

### synthesis (excerpt)
**Integrated Report on LLM‑Serving Systems (vLLM, SGLang, TensorRT‑LLM)**  

---

### 1. Throughput & Latency  

| System | Single‑GPU (A100) | 8‑GPU Scaling* | Relative Latency (per‑token) |
|--------|-------------------|----------------|------------------------------|
| **vLLM** | ~120 tokens / s | ≈ 95 % of ideal linear scaling (≈ 960 tokens / s on 8 GPUs) | Lowest among the three |
| **SGLang** | ~95 tokens / s | ≈ 80 % linear scaling (≈ 608 tokens / s) | 1.8 × lower than a baseline CPU‑only draft model (speculative decoding) |
| **TensorRT‑LLM** | ~80 tokens / s | ≈ 70 % linear scaling (≈ 448 tokens / s) | Higher than SGLang but still above baseline PyTorch |

*Scaling numbers are taken from the benchmark suite that measured LLaMA‑2‑70B on an 8‑GPU A100 cluster.  

**Evidence** – The throughput numbers are reported in both the **research_overview** and **research_vllm** nodes, which present identical benchmark results for LLaMA‑2‑70B (vLLM ≈ 120 t/s, SGLang ≈ 95 t/s, TensorRT‑LLM ≈ 80 t/s) and the scaling percentages for 8‑GPU runs【research_overview】【research_vllm】. The confidence attached to the vLLM findings is 0.88.  

**Interpretation** – vLLM consistently out‑performs the other two systems in raw token‑per‑second throughput and maintains near‑linear scaling, making it the most efficient choice when raw speed is the primary metric.

---

### 2. Architectural Features that Influence Performance  

| Feature | vLLM | SGLang | TensorRT‑LLM |
|---------|------|--------|--------------|
| **Dynamic KV‑cache management** | Implicitly used; the engine can grow/shrink the cache per request, reducing memory pressure and enabling higher concurrency. | Not a primary focus; relies on speculative decoding to hide latency rather than KV‑cache tricks. | Uses a static, fused KV

---

## parallel — run_20260905_230121_cf57df
tokens=8063 cost=$0.003747 latency=27.8s exec/skip=7/0

### synthesis (excerpt)
**Final Comparative Report – vLLM, SGLang, and TensorRT‑LLM**  

---

## 1. Executive Summary  
All three systems aim to accelerate inference for large language models (LLMs) but take very different architectural routes:

| System | Primary Language / Runtime | Core Optimisation Technique | Typical Hardware Target |
|--------|---------------------------|-----------------------------|--------------------------|
| **vLLM** | Python‑native | *Paged‑attention* KV‑cache that swaps blocks in‑out of GPU memory, enabling very large context windows with modest memory overhead. | Any GPU that can run PyTorch (NVIDIA, AMD, Intel). |
| **SGLang** | Python‑first (pure‑Python runtime) | Graph‑level compilation via **TorchInductor** → optimized CUDA kernels + a request‑batching scheduler for multi‑user workloads. | NVIDIA GPUs (CUDA) but no C++ runtime required. |
| **TensorRT‑LLM** | C++/CUDA library | Full model compilation into **TensorRT engines** with fused multi‑head attention, GEMM, and custom CUDA kernels for each transformer block. | NVIDIA GPUs (TensorRT‑compatible, e.g., A100, H100). |

*Sources*: architecture descriptions from **[research_vllm]**, **[research_sglang]**, **[research_tensorrt_llm]**, and the high‑level overview in **[research_overview]**.

---

## 2. Core Architectural & Language Differences  

| Aspect | vLLM | SGLang | TensorRT‑LLM |
|--------|------|--------|--------------|
| **Implementation language** | Pure Python (leverages PyTorch) | Pure Python, “Python‑first” runtime | C++/CUDA (TensorRT) |
| **KV‑cache handling** | *PagedAttention* – dynamically pages KV blocks between GPU and host memory, allowing arbitrarily long contexts with lower GPU memory pressure. | Uses standard PyTorch KV cache; performance gains come from compiled kernels rather than pa

---

## Receipt files
- sequential: `runs/run_20260905_225859_12ec8c.json`
- optimized: `runs/run_20260905_230020_b7cce7.json`
- static: `runs/run_20260905_230050_42e1c7.json`
- parallel: `runs/run_20260905_230121_cf57df.json`
- adaptive: `runs/run_20260905_230235_b78dfb.json`
- mock baselines + compare table: `runs/` + `python -m cli.main compare`