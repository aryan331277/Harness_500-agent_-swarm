from __future__ import annotations
import os, yaml
from typing import Dict, Any

_DEFAULT_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "configs", "models.yaml")

class ModelRegistry:
    def __init__(self, path: str | None = None):
        path = path or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "configs", "models.yaml"))
        with open(path) as f:
            cfg = yaml.safe_load(f)
        self.models: Dict[str, dict] = cfg.get("models", {})
        self.tiers: Dict[str, str] = cfg.get("tiers", {})

    defTier = None
    def resolve(self, name_or_tier: str) -> str:
        if name_or_tier in self.models:
            return name_or_tier
        if name_or_tier in self.tiers:
            return self.tiers[name_or_tier]
        return list(self.models.keys())[0]

    def profile(self, model: str) -> dict:
        m = self.resolve(model)
        return self.models[m]

    def quality(self, model: str, task_type: str) -> float:
        p = self.profile(model)
        return float(p.get("quality", {}).get(task_type, 0.7))
