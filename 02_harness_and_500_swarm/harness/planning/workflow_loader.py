"""Path B: Load a YAML/JSON workflow file directly into an AGHGraph.

Workflow YAML format
--------------------
task: "Describe the overall task"
nodes:
  - id: unique_node_id
    description: "What this node does"
    task_type: extraction|classification|reasoning|synthesis|coding|verification|summarization
    dependencies: []          # list of node ids this depends on
    estimated_difficulty: 0.5 # 0.0-1.0
    optional: false
    intent_relevance: 1.0     # 0.0-1.0; low -> EV-prune candidate
    verification_required: false
    model_policy: auto         # auto|cheap|medium|strong|<model-name>
    timeout: 60
    provides: []               # semantic labels this node produces
    requires: []               # semantic labels this node needs
"""
from __future__ import annotations
import json, re
from pathlib import Path
from ..core.graph import AGHGraph
from ..core.node import Node


def load_workflow(path: str) -> tuple[str, AGHGraph]:
    """Load a .yaml or .json workflow file. Returns (task_description, graph)."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Workflow file not found: {path}")
    raw = p.read_text(encoding="utf-8")
    if p.suffix in (".yaml", ".yml"):
        import yaml
        data = yaml.safe_load(raw)
    elif p.suffix == ".json":
        data = json.loads(raw)
    else:
        # try yaml first, then json
        try:
            import yaml
            data = yaml.safe_load(raw)
        except Exception:
            data = json.loads(raw)

    if not isinstance(data, dict):
        raise ValueError("Workflow file must be a YAML/JSON mapping with 'task' and 'nodes' keys")

    task = data.get("task", p.stem.replace("_", " "))
    node_defs = data.get("nodes", [])
    if not node_defs:
        raise ValueError("Workflow file has no 'nodes' defined")

    g = AGHGraph()
    for nd in node_defs:
        # slug-safe id
        nd["id"] = re.sub(r"[^a-z0-9_]", "_", str(nd.get("id", "node")).lower().strip("_"))
        node = Node(**{k: v for k, v in nd.items() if k in Node.model_fields})
        g.add_node(node)

    errs = g.validate()
    if errs:
        raise ValueError("Workflow graph validation failed:\n" + "\n".join(errs))
    return task, g
