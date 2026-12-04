from __future__ import annotations
from ..models.registry import ModelRegistry

def estimate(registry: ModelRegistry, model: str, task_type: str, difficulty: float, in_tokens: int = 1200) -> dict:
    p = registry.profile(model)
    q = registry.quality(model, task_type)
    # harder tasks lose quality on weak models
    q_adj = max(0.05, q - 0.25 * difficulty * (1.0 if "cheap" in model or "8b" in model else 0.3))
    out_tokens = int(200 + difficulty * 500)
    cost = in_tokens / 1000 * float(p.get("input_price_per_1k", 0)) + out_tokens / 1000 * float(p.get("output_price_per_1k", 0))
    lat = float(p.get("expected_latency_ms", 800)) * (1 + 0.5 * difficulty)
    return {"model": model, "quality": round(q_adj, 3), "cost_usd": round(cost, 6), "latency_ms": round(lat, 1), "out_tokens": out_tokens}
