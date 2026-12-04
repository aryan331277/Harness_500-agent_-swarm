from __future__ import annotations
import hashlib, json, os, re


def _tokset(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", (s or "").lower()))


def jaccard(a: str, b: str) -> float:
    ta, tb = _tokset(a), _tokset(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


class FileCache:
    """Exact cache + semantic-dedup helper. Answers: what compute did we avoid?"""

    def __init__(self, path: str = "experiments/cache.json"):
        self.path = path
        self.store: dict = {}
        if os.path.exists(path):
            try:
                self.store = json.load(open(path))
            except Exception:
                self.store = {}
        self.hits = 0
        self.puts = 0

    @staticmethod
    def key(node_id: str, inputs: dict, model: str = "") -> str:
        norm = json.dumps({"n": node_id, "m": model,
                           "i": str(inputs)[:500].lower().strip()}, sort_keys=True)
        return hashlib.md5(norm.encode()).hexdigest()

    @staticmethod
    def semantic_key(text: str) -> str:
        """Normalized token-set signature for near-duplicate detection."""
        toks = sorted(_tokset(text))
        return hashlib.md5(" ".join(toks[:80]).encode()).hexdigest()

    def get(self, k: str):
        v = self.store.get(k)
        if v is not None:
            self.hits += 1
        return v

    def put(self, k: str, v):
        self.store[k] = v
        self.puts += 1
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        json.dump(self.store, open(self.path, "w"), indent=1)

    def is_duplicate(self, text: str, threshold: float = 0.85) -> tuple[bool, float]:
        """Semantic dedup: is this output a near-duplicate of something cached?"""
        best = 0.0
        for v in self.store.values():
            cand = v.get("finding", "") if isinstance(v, dict) else str(v)
            if not cand:
                continue
            j = jaccard(text, cand)
            best = max(best, j)
            if best >= threshold:
                return True, round(best, 3)
        return False, round(best, 3)
