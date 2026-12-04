from harness.core.node import Node
from harness.optimization.pruning import decide

def test_required_never_skipped():
    assert decide(Node(id="x", optional=False))["decision"] == "EXECUTE"

def test_low_value_optional_skipped():
    n = Node(id="y", optional=True, estimated_difficulty=0.1, intent_relevance=0.05)
    assert decide(n, threshold=99)["decision"] == "SKIP"
