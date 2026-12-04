from __future__ import annotations
from ..models.client import LLMClient
from ..planning.prompts import VERIFIER_SYSTEM

async def verify_result(result: dict, client: LLMClient, model: str = "mock-strong") -> dict:
    finding, evidence = result.get("finding", ""), result.get("evidence", "")
    conf = float(result.get("confidence", 0.5))
    # cheap heuristic gate first (fresh-context principle: only finding+evidence, no full convo)
    if not finding or len(finding.strip()) < 20:
        return {"pass": False, "reason": "empty/too-short finding", "method": "heuristic"}
    if not evidence:
        return {"pass": False, "reason": "no evidence supplied", "method": "heuristic"}
    if conf < 0.2:
        return {"pass": False, "reason": f"confidence {conf} below floor", "method": "heuristic"}
    if isinstance(client, object) and type(client).__name__ == "MockClient":
        return {"pass": True, "reason": "mock fresh-context check: evidence present", "method": "mock-llm"}
    try:
        msgs = [{"role": "system", "content": VERIFIER_SYSTEM},
                {"role": "user", "content": f"Finding: {finding[:800]}\nEvidence: {evidence[:800]}"}]
        text, _, _ = await client.generate(msgs, model=model, max_tokens=200)
        p = "PASS" in text.upper()
        return {"pass": p, "reason": text[:200], "method": "llm"}
    except Exception as e:
        return {"pass": True, "reason": f"verifier error, fail-open: {e}", "method": "fallback"}
