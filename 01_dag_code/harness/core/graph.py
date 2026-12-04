from __future__ import annotations
import networkx as nx
from typing import Dict, List, Any
from .node import Node

class AGHGraph:
    def __init__(self):
        self.dag = nx.DiGraph()
        self.nodes: Dict[str, Node] = {}

    def add_node(self, node: Node):
        self.nodes[node.id] = node
        self.dag.add_node(node.id)
        for dep in node.dependencies:
            self.dag.add_edge(dep, node.id)

    def validate(self) -> list[str]:
        errors = []
        for nid, n in self.nodes.items():
            for dep in n.dependencies:
                if dep not in self.nodes:
                    errors.append(f"{nid}: missing dependency {dep}")
        if not nx.is_directed_acyclic_graph(self.dag):
            errors.append("graph has a cycle: " + str(list(nx.simple_cycles(self.dag))[:1]))
        return errors

    def edges(self) -> list[tuple[str, str]]:
        return list(self.dag.edges())

    def critical_path(self) -> list[str]:
        try:
            return nx.dag_longest_path(self.dag)
        except Exception:
            return []

    def to_dict(self) -> dict:
        return {
            "nodes": [n.model_dump() for n in self.nodes.values()],
            "edges": [[a, b] for a, b in self.dag.edges()],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "AGHGraph":
        g = cls()
        for nd in d.get("nodes", []):
            g.add_node(Node(**nd))
        # re-add edges explicitly (add_node already adds from dependencies)
        for a, b in d.get("edges", []):
            if g.dag.has_node(a) and g.dag.has_node(b):
                if not g.dag.has_edge(a, b):
                    g.dag.add_edge(a, b)
                    if b in g.nodes and a not in g.nodes[b].dependencies:
                        g.nodes[b].dependencies.append(a)
        return g

    def ascii_render(self) -> str:
        lines = []
        for nid in nx.topological_sort(self.dag) if len(self.dag) else []:
            n = self.nodes[nid]
            deps = ",".join(n.dependencies) or "ROOT"
            flag = " (optional)" if n.optional else ""
            lines.append(f"{nid} [{n.task_type}/{n.model_assigned or n.model_policy}]{flag} <- {deps}")
        return "\n".join(lines) if lines else "(empty graph)"
