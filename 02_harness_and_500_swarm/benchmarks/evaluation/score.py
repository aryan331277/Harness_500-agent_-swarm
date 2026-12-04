"""Content-grounded quality scoring + optional LLM rubric judge.

Two layers:
1. evidence_score() — deterministic, measures the ACTUAL synthesis text:
   coverage (node findings present in synthesis), grounding (evidence cited),
   penalties for failures/unverified nodes. No node-count proxy.
2. judge_quality() — async LLM rubric (0-1) on coverage/factuality/coherence.
   Works with MockClient (heuristic) and real Groq models.
"""
from __future__ import annotations
import re


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", (s or "").lower()))


def evidence_score(receipt: dict) -> dict:
    synth = receipt.get("synthesis", "") or ""
    trace = receipt.get("trace", [])
    status = receipt.get("status", {})
    # collect node findings from trace events (success payloads carry finding excerpts)
    findings: dict[str, str] = {}
    for e in trace:
        if isinstance(e, dict) and e.get("event") == "success" and "finding" in e:
            findings[e.get("node", "")] = e["finding"]
    # fallback: use results embedded in reliability.verification keys as executed nodes
    ver = (receipt.get("reliability", {}) or {}).get("verification", {}) or {}
    st = receipt.get("compute", {})
    synth_tok = _tokens(synth)
    if not synth.strip():
        return {"quality": 0.0, "coverage": 0.0, "grounding": 0.0,
                "reason": "empty synthesis"}
    # coverage: fraction of executed nodes whose finding keywords appear in synthesis
    executed = [n for n, s in status.items() if s == "SUCCESS"] or list(findings.keys())
    covered = 0
    for nid in executed:
        f = findings.get(nid, nid)
        ft = _tokens(f) - {"finding", "based", "ctx", "mock", "medium", "strong", "cheap"}
        if not ft:
            continue
        overlap = len(ft & synth_tok) / max(1, len(ft))
        if overlap >= 0.15:
            covered += 1
    coverage = covered / max(1, len(executed))
    # grounding: synthesis cites evidence ([node], 【node】, or "Evidence" mentions)
    cites = len(re.findall(r"\[research|\[pricing|\[benchmark|\[synth|【\w+】|evidence|source", synth, re.I))
    grounding = min(1.0, cites / max(1, len(executed)))
    # penalties
    fails = sum(1 for s in status.values() if s in ("FAILED", "TIMEOUT", "BLOCKED"))
    fail_pen = min(0.3, 0.1 * fails)
    unverified = sum(1 for v in ver.values() if isinstance(v, dict) and not v.get("pass", True))
    ver_pen = min(0.2, 0.1 * unverified)
    q = 0.5 * coverage + 0.3 * grounding + 0.2 * (1.0 if synth and len(synth) > 200 else 0.5)
    q = max(0.0, min(1.0, q - fail_pen - ver_pen))
    return {"quality": round(q, 3), "coverage": round(coverage, 3),
            "grounding": round(grounding, 3),
            "reason": f"covered {covered}/{len(executed)}, cites {cites}, fails {fails}"}


def quality_score(receipt: dict) -> float:
    """Backward-compat entry: content-grounded score; prefers stored LLM judge."""
    q = (receipt.get("quality", {}) or {}).get("judge_overall")
    if isinstance(q, (int, float)):
        return round(float(q), 3)
    return evidence_score(receipt)["quality"]


JUDGE_PROMPT = (
    "Score this agentic-task synthesis 0-10 on each: coverage, factuality, coherence. "
    "Reply exactly: coverage=X factuality=Y coherence=Z"
)


async def judge_quality(synthesis: str, task: str, client, model: str) -> dict:
    msgs = [{"role": "system", "content": "You are a strict evaluation judge. Reply with scores only."},
            {"role": "user", "content": f"Task: {task}\nSynthesis:\n{synthesis[:2500]}\n{JUDGE_PROMPT}"}]
    models = [model] + (["openai/gpt-oss-20b"] if model != "openai/gpt-oss-20b"
                         and type(client).__name__ != "MockClient" else [])
    text = ""
    try:
        for m in models:  # strong first, cheap fallback; reasoning models flake empty
            for _ in range(2):
                text, tin, tout = await client.generate(msgs, model=m, max_tokens=150)
                if text and text.strip():
                    break
            if text and text.strip():
                model = m
                break
    except Exception as e:
        return {"judge_overall": None, "judge_error": str(e)[:200]}
    if type(client).__name__ == "MockClient":
        # deterministic heuristic: reward length + structure, bounded
        import hashlib
        h = int(hashlib.md5(synthesis.encode()).hexdigest()[:4], 16) % 20
        base = min(0.85, 0.45 + len(synthesis) / 6000 + h / 500)
        return {"judge_overall": round(base, 3), "judge_raw": text[:200], "method": "mock-judge"}
    m = dict(re.findall(r"(coverage|factuality|coherence)\s*=\s*(\d+(?:\.\d+)?)", text, re.I))
    try:
        vals = [min(10.0, float(m[k])) / 10 for k in ("coverage", "factuality", "coherence") if k in m]
        if not vals:
            return {"judge_overall": None, "judge_raw": text[:300], "method": "llm-unparseable"}
        return {"judge_overall": round(sum(vals) / len(vals), 3), "judge_raw": text[:300],
                "method": "llm", "judge_model": model,
                "judge_detail": {k: float(m[k]) for k in m}}
    except Exception:
        return {"judge_overall": None, "judge_raw": text[:300], "method": "llm-error"}
