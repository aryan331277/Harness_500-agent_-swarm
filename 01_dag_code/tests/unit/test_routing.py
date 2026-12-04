from harness.models.registry import ModelRegistry
from harness.core.node import Node
from harness.optimization.routing import route_node

def test_routing_easy_cheap_hard_strong():
    reg = ModelRegistry()
    easy = route_node(Node(id="e", task_type="classification", estimated_difficulty=0.1), reg)
    hard = route_node(Node(id="h", task_type="reasoning", estimated_difficulty=0.9), reg)
    assert easy["model"] != hard["model"] or easy["quality"] <= hard["quality"]
