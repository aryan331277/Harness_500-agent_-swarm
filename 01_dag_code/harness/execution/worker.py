from __future__ import annotations
from ..core.node import Node
from ..models.client import LLMClient
from ..models.registry import ModelRegistry
from ..planning.prompts import WORKER_SYSTEM, DEPARTMENT_SYSTEMS

async def run_node(node: Node, dep_outputs: dict, client: LLMClient, model: str) -> dict:
    ctx = "\n".join(f"[{k}] {str(v)[:600]}" for k, v in dep_outputs.items())
    sys_prompt = DEPARTMENT_SYSTEMS.get(getattr(node, "department", ""), WORKER_SYSTEM)
    user_prompt = f"Task ({node.id}, type={node.task_type}): {node.description}\nDependencies context:\n{ctx or '(none)'}"
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]
    max_tok = getattr(node, "max_tokens", 250) or 250
    text, tin, tout = await client.generate(messages, model=model, max_tokens=max_tok)
    # evidence-based confidence (real signal, not a formula of tier alone):
    # rich output + real dependency evidence -> high; thin/empty evidence -> low.
    ev_len = len(ctx.strip())
    out_len = len(text.strip())
    tier_prior = 0.12 if "strong" in model else (0.0 if "medium" in model else -0.06)
    richness = min(0.25, out_len / 4000)  # ~1000 chars -> +0.25
    grounding = 0.15 if ev_len > 200 else (-0.15 if ev_len == 0 and node.dependencies else 0.0)
    difficulty_pen = -0.12 * node.estimated_difficulty
    conf = 0.55 + tier_prior + richness + grounding + difficulty_pen
    conf = max(0.05, min(0.97, conf))
    return {"node_id": node.id, "finding": text, "evidence": ctx[:800] or text[:400],
            "confidence": round(conf, 2), "tokens_in": tin, "tokens_out": tout, "model": model}
