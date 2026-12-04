from __future__ import annotations
import time

class Tracer:
    def __init__(self, run_id: str):
        self.run_id = run_id
        self.t0 = time.time()
        self.events: list[dict] = []

    def event(self, node_id: str, kind: str, **kw):
        self.events.append({"t_ms": round((time.time() - self.t0) * 1000, 1),
                            "node": node_id, "event": kind, **kw})

    def to_list(self):
        return self.events
