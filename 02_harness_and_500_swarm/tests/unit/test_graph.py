from harness.core.graph import AGHGraph
from harness.core.node import Node

def test_validate_missing_dep():
    g = AGHGraph()
    g.add_node(Node(id="b", dependencies=["a"]))
    assert any("missing" in e for e in g.validate())

def test_optimize_removes_fake_edge():
    from harness.optimization.dag import optimize_dag
    g = AGHGraph()
    g.add_node(Node(id="a", provides=["overview"], requires=[]))
    g.add_node(Node(id="b", dependencies=["a"], provides=["x"], requires=["overview"]))
    g.add_node(Node(id="c", dependencies=["b"], provides=["y"], requires=["overview"]))
    rep = optimize_dag(g)
    assert rep["valid"]
