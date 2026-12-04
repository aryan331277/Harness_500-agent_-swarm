import pytest, asyncio
from harness.planning.org_chart_planner import mock_org_chart_plan
from harness.execution.adaptive import generate_standup_report
from harness.execution.executor import synthesize_team_deliverables
from harness.execution.scheduler import execute_graph
from harness.models.client import MockClient
from harness.core.state import NodeStatus

def test_mock_org_chart_plan_headcount_and_structure():
    goal = "Map 150 AI developer tools and rank them for a 20-person startup"
    brief, graph = mock_org_chart_plan(goal, total_agents=300)
    
    # 1. Total headcount should sum to 300
    alloc = brief["headcount_allocation"]
    assert sum(alloc.values()) == 300
    assert set(alloc.keys()) == {"research", "data", "build", "qa", "editorial"}
    
    # 2. Graph validity
    errs = graph.validate()
    assert not errs, f"Validation errors: {errs}"
    
    # 3. All departments represented in nodes
    node_depts = {n.department for n in graph.nodes.values()}
    assert node_depts == {"research", "data", "build", "qa", "editorial"}
    
    # 4. Critical path covers research -> data -> build -> qa -> editorial
    crit = graph.critical_path()
    assert len(crit) >= 4
    assert graph.nodes[crit[0]].department == "research"
    assert graph.nodes[crit[-1]].department == "editorial"


def test_standup_report_generation():
    _, graph = mock_org_chart_plan("Test Standup", total_agents=100)
    status = {nid: "PENDING" for nid in graph.nodes}
    r_nodes = [nid for nid, n in graph.nodes.items() if n.department == "research"]
    status[r_nodes[0]] = "SUCCESS"
    if len(r_nodes) > 1:
        status[r_nodes[1]] = "RUNNING"
    
    report = generate_standup_report(graph, {}, status)
    assert "lines" in report
    assert len(report["lines"]) >= 5
    # research line should reflect progress
    research_line = [l for l in report["lines"] if "research" in l][0]
    assert f"1/{len(r_nodes)} done" in research_line


@pytest.mark.asyncio
async def test_qa_bounce_back_loop():
    # Construct a mini 2-node graph: worker node -> QA node
    from harness.core.graph import AGHGraph
    from harness.core.node import Node
    
    g = AGHGraph()
    worker = Node(
        id="data_extract",
        department="data",
        description="Extract raw stats",
        max_retries=2,
        provides=["stats"]
    )
    qa = Node(
        id="qa_check",
        department="qa",
        task_type="verification",
        description="Audit stats",
        dependencies=["data_extract"],
        max_retries=1,
        requires=["stats"]
    )
    g.add_node(worker)
    g.add_node(qa)
    
    class RejectingClient(MockClient):
        calls = 0
        async def generate(self, messages, model="mock-medium", max_tokens=800):
            self.calls += 1
            prompt = "\n".join(m.get("content", "") for m in messages)
            if "qa_check" in prompt:
                # First time reject/bounce, second time pass
                if self.calls <= 2:
                    return "BOUNCE: claim lacks source citation", 10, 10
                return "PASS: verified source", 10, 10
            return "Extracted stats v1", 10, 10

    client = RejectingClient()
    sched = await execute_graph(g, client, max_parallel=2)
    
    # Should record the bounce-back action
    bounced = [a for a in sched.get("adaptive_actions", []) if a.get("action") == "BOUNCE_BACK"]
    assert len(bounced) >= 1
    assert bounced[0]["node"] == "data_extract"
    assert "BOUNCE" in bounced[0]["reason"]
    # Final worker should have received critique and completed
    assert sched["status"]["data_extract"] == NodeStatus.SUCCESS.value
    assert sched["status"]["qa_check"] == NodeStatus.SUCCESS.value


@pytest.mark.asyncio
async def test_synthesize_team_deliverables():
    client = MockClient()
    findings = {
        "research_1": {"finding": "Found 150 AI tools with pricing models."},
        "data_clean": {"finding": "Master table sorted into categories."},
        "qa_audit": {"finding": "PASS: all claims checked."}
    }
    res = await synthesize_team_deliverables(findings, client, "mock-strong")
    assert "full_bundle" in res
    assert len(res["full_bundle"]) > 0


def test_groq_multi_key_pool_round_robin():
    from harness.models.client import GroqClient
    keys = ["key_alpha", "key_beta", "key_gamma"]
    client = GroqClient(api_key=keys)
    assert len(client.api_keys) == 3
    # Verify round-robin selection
    k1 = client._get_next_key()
    k2 = client._get_next_key()
    k3 = client._get_next_key()
    k4 = client._get_next_key()
    assert [k1, k2, k3] == keys
    assert k4 == keys[0]


def test_parse_groq_reset_time():
    from harness.models.client import parse_groq_reset_time
    assert parse_groq_reset_time("2.5s") == 2.5
    assert parse_groq_reset_time("500ms") == 0.5
    assert parse_groq_reset_time("1m30s") == 90.0
    assert parse_groq_reset_time("45s") == 45.0
    assert parse_groq_reset_time("") == 0.0
    assert parse_groq_reset_time(None) == 0.0


@pytest.mark.asyncio
async def test_groq_rate_limiter_capacity_and_cooldown():
    import time
    from harness.models.client import GroqRateLimiter
    keys = ["k1", "k2"]
    limiter = GroqRateLimiter(keys, rpm_per_key=2)
    
    # First 2 calls on k1 and k2 should be distributed
    slot1 = await limiter.acquire_slot()
    slot2 = await limiter.acquire_slot()
    assert {slot1, slot2} == {"k1", "k2"}
    
    # Put k1 on cooldown
    limiter.set_cooldown("k1", time.time() + 10.0)
    slot3 = await limiter.acquire_slot()
    # Must pick k2 because k1 is on cooldown
    assert slot3 == "k2"
    
    # Dynamically adding a 3rd key expands capacity immediately
    limiter.add_key("k3")
    slot4 = await limiter.acquire_slot()
    assert slot4 == "k3"

