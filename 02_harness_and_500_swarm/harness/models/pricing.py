from .registry import ModelRegistry

def estimate_cost_usd(registry: ModelRegistry, model: str, in_tokens: int, out_tokens: int) -> float:
    p = registry.profile(model)
    return in_tokens / 1000 * float(p.get("input_price_per_1k", 0)) + out_tokens / 1000 * float(p.get("output_price_per_1k", 0))
