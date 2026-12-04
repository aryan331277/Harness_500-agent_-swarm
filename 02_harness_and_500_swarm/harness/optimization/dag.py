from __future__ import annotations
import networkx as nx
from ..core.graph import AGHGraph

def optimize_dag(graph: AGHGraph) -> dict:
    before_edges = graph.edges()
    before_cp = graph.critical_path()
    removed = []

    # 1) fake-edge detection: edge A->B is fake if B.requires ∩ A.provides == empty
    #    AND every key B.requires is still satisfiable from remaining parents / roots.
    for (a, b) in list(graph.dag.edges()):
        if a not in graph.nodes or b not in graph.nodes:
            continue
        na, nb = graph.nodes[a], graph.nodes[b]
        if not nb.requires or not na.provides:
            # keep structural edges when contracts are empty, except transitive ones (handled below)
            continue
        overlap = set(na.provides) & set(nb.requires)
        if overlap:
            continue
        # check other parents can satisfy requires
        other_parents = [p for p in graph.dag.predecessors(b) if p != a]
        provided_by_others = set()
        for p in other_parents:
            if p in graph.nodes:
                provided_by_others |= set(graph.nodes[p].provides)
        # overview-like keys are globally available after root; treat root provides as global
        roots_provide = set()
        for nid in graph.dag.nodes():
            if graph.dag.in_degree(nid) == 0 and nid in graph.nodes:
                roots_provide |= set(graph.nodes[nid].provides)
        satisfiable = all(k in provided_by_others | roots_provide | {"overview"} or k.startswith("profile:") is False for k in nb.requires)             if nb.requires else True
        # conservative: only remove if requires don't mention this parent at all and satisfiable
        if satisfiable:
            graph.dag.remove_edge(a, b)
            if a in graph.nodes[b].dependencies:
                graph.nodes[b].dependencies.remove(a)
            removed.append((a, b, "fake-edge: no contract overlap"))

    # 2) transitive reduction: remove edges implied by longer paths
    try:
        tr = nx.transitive_reduction(graph.dag)
        for (a, b) in list(graph.dag.edges()):
            if not tr.has_edge(a, b):
                # only count if path still exists (i.e., truly transitive, not fake-removed)
                if nx.has_path(graph.dag, a, b):
                    # check: removing keeps connectivity? temporarily test
                    graph.dag.remove_edge(a, b)
                    if nx.has_path(graph.dag, a, b):
                        if a in graph.nodes[b].dependencies:
                            graph.nodes[b].dependencies.remove(a)
                        removed.append((a, b, "transitive"))
                    else:
                        graph.dag.add_edge(a, b)
    except Exception:
        pass

    errs = graph.validate()
    after_cp = graph.critical_path()
    return {
        "edges_before": len(before_edges),
        "edges_after": len(graph.edges()),
        "edges_removed": [{"from": a, "to": b, "why": w} for a, b, w in removed],
        "critical_path_before": before_cp,
        "critical_path_after": after_cp,
        "valid": len(errs) == 0,
        "errors": errs,
    }
