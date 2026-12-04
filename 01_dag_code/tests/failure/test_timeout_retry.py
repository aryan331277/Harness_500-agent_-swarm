import pytest
from harness.core.graph import AGHGraph
from harness.core.node import Node
from harness.execution.scheduler import execute_graph
from harness.models.client import LLMClient

class Flaky(LLMClient):
    def __init__(self): self.n = 0
    async def generate(self, messages, model="m", max_tokens=800):
        self.n += 1
        if self.n == 1: raise RuntimeError("boom")
        return "ok finding with enough length here", 10, 20

@pytest.mark.asyncio
async def test_retry_recovers():
    g = AGHGraph()
    g.add_node(Node(id="a", max_retries=1, timeout=10))
    res = await execute_graph(g, Flaky())
    assert res["status"]["a"] == "SUCCESS"
