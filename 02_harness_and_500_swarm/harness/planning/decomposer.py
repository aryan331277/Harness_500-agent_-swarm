from __future__ import annotations
import re
from ..core.node import Node

def _topics_from_task(task: str) -> list[str]:
    # pick out comma/and-separated entities + known engines
    known = ["vllm", "sglang", "tensorrt-llm", "tgi", "triton", "llama.cpp", "ollama"]
    found = [k for k in known if k.replace("-", " ") in task.lower() or k in task.lower()]
    if len(found) >= 2:
        return found
    parts = re.split(r",|\band\b|\bvs\b|\bversus\b|\bcompare\b", task, flags=re.I)
    parts = [re.sub(r"[^A-Za-z0-9 +\-\.]", "", p).strip(" .") for p in parts]
    parts = [p for p in parts if len(p) > 2][:4]
    return parts if len(parts) >= 2 else [task[:40], task[40:80] or "context analysis"]

def _slug(t: str, i: int) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", t.lower().strip()).strip("_")[:20].strip("_")
    return f"research_{s or str(i)}"

def _pricing_relevance(task: str, intent: float = 1.0) -> float:
    """User-intent signal: pricing branch matters iff the task asks about cost/price/budget."""
    t = task.lower()
    hits = sum(1 for k in ("pric", "cost", "budget", "cheap", "expensive", "$") if k in t)
    base = 0.85 if hits >= 2 else (0.7 if hits == 1 else 0.3)
    return round(max(0.0, min(1.0, base * intent)), 2)


def naive_serial_plan(task: str, intent: float = 1.0) -> list[Node]:
    """Deliberately naive chain A->B->C... so the DAG optimizer has fake edges to remove (Gate 4 baseline)."""
    topics = _topics_from_task(task)
    nodes: list[Node] = []
    nodes.append(Node(id="research_overview", description=f"Broad research: {task}",
        task_type="extraction", dependencies=[], estimated_difficulty=0.3,
        provides=["overview"], requires=[], verification_required=False, timeout=60))
    prev = "research_overview"
    seen: set[str] = set()
    for i, t in enumerate(topics):
        nid = _slug(t, i)
        if nid in seen:
            nid = f"{nid}_{i}"
        seen.add(nid)
        nodes.append(Node(id=nid, description=f"Deep research on {t}",
            task_type="extraction", dependencies=[prev], estimated_difficulty=0.4,
            provides=[f"profile:{nid}"], requires=["overview"],
            verification_required=True, timeout=60))
        prev = nid
    nodes.append(Node(id="pricing_analysis", description="Analyze pricing/cost tradeoffs",
        task_type="classification", dependencies=[prev], estimated_difficulty=0.35,
        optional=True, intent_relevance=_pricing_relevance(task, intent), provides=["pricing"], requires=["overview"],
        timeout=45))
    nodes.append(Node(id="benchmark_analysis", description="Compare benchmarks and claims",
        task_type="reasoning", dependencies=["pricing_analysis"], estimated_difficulty=0.75,
        provides=["benchmarks"], requires=["overview"], verification_required=True, timeout=60))
    nodes.append(Node(id="synthesis", description="Final synthesis report",
        task_type="synthesis", dependencies=["benchmark_analysis"], estimated_difficulty=0.7,
        provides=["report"], requires=["benchmarks", "pricing"],
        verification_required=False, timeout=60))
    return nodes

def hand_static_plan(task: str) -> list[Node]:
    """Better hand-designed DAG (B3 baseline): fan-out research, fan-in synthesis."""
    topics = _topics_from_task(task)
    nodes = [Node(id="research_overview", description=f"Broad research: {task}",
        task_type="extraction", dependencies=[], estimated_difficulty=0.3,
        provides=["overview"], requires=[], timeout=60)]
    researchers = []
    for i, t in enumerate(topics):
        nid = re.sub(r"[^a-z0-9_]", "_", f"research_{t.lower().strip()}"[:32].replace(" ", "_"))
        nodes.append(Node(id=nid, description=f"Deep research on {t}",
            task_type="extraction", dependencies=["research_overview"], estimated_difficulty=0.4,
            provides=[f"profile:{nid}"], requires=["overview"], verification_required=True, timeout=60))
        researchers.append(nid)
    nodes.append(Node(id="pricing_analysis", description="Pricing analysis",
        task_type="classification", dependencies=["research_overview"], estimated_difficulty=0.35,
        optional=True, intent_relevance=_pricing_relevance(task), provides=["pricing"], requires=["overview"], timeout=45))
    nodes.append(Node(id="benchmark_analysis", description="Benchmark reasoning",
        task_type="reasoning", dependencies=researchers, estimated_difficulty=0.75,
        provides=["benchmarks"], requires=["overview"] + [f"profile:{r}" for r in researchers],
        verification_required=True, timeout=60))
    nodes.append(Node(id="synthesis", description="Final synthesis",
        task_type="synthesis", dependencies=["benchmark_analysis", "pricing_analysis"],
        estimated_difficulty=0.7, provides=["report"], requires=["benchmarks", "pricing"], timeout=60))
    return nodes
