import pytest
from harness.planning.planner import build_graph
from harness.models.registry import ModelRegistry
from harness.models.client import MockClient
from harness.optimization.optimizer import optimize_graph
from harness.execution.executor import run_end_to_end
from harness.observability.tracer import Tracer

@pytest.mark.asyncio
async def test_gate1_e2e():
    g = build_graph("Compare vLLM, SGLang and TensorRT-LLM", mode="naive")
    assert len(g.validate()) == 0
    reg = ModelRegistry()
    rep = optimize_graph(g, reg)
    skips = {s["node"] for s in rep["skip_candidates"]}
    res = await run_end_to_end(g, MockClient(), Tracer("t"), skip_nodes=skips)
    assert res["status"]["synthesis"] != "FAILED" if "synthesis" in res["status"] else True
    assert res.get("synthesis")
    assert res["reduced_count"] >= 1
