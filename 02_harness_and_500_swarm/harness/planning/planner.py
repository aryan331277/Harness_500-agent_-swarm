from __future__ import annotations
import asyncio
from ..core.graph import AGHGraph
from .decomposer import naive_serial_plan, hand_static_plan


def build_graph(task: str, mode: str = "naive", intent: float = 1.0) -> AGHGraph:
    """Build a graph from a task string.

    mode:
      naive  — naive serial chain (original baseline, lots of fake edges for optimizer)
      hand   — hand-designed fan-out DAG (stronger baseline)
    """
    nodes = hand_static_plan(task) if mode == "hand" else naive_serial_plan(task, intent)
    g = AGHGraph()
    for n in nodes:
        g.add_node(n)
    errs = g.validate()
    if errs:
        raise ValueError("; ".join(errs))
    return g


def build_graph_from_workflow(path: str) -> tuple[str, AGHGraph]:
    """Path B: load a YAML/JSON workflow file."""
    from .workflow_loader import load_workflow
    return load_workflow(path)


async def build_graph_from_llm(task: str, api_key: str, max_nodes: int = 14) -> tuple[str, AGHGraph]:
    """Path A: call Groq to dynamically plan a DAG for task."""
    from .llm_planner import llm_plan
    return await llm_plan(task, api_key, max_nodes=max_nodes)


async def build_graph_from_org_chart(goal: str, api_key: str | None = None,
                                     total_agents: int = 300, use_mock: bool = False) -> tuple[dict, AGHGraph]:
    """Team Lead mode: generate a 5-department org chart & swarm DAG."""
    from .org_chart_planner import mock_org_chart_plan, llm_org_chart_plan
    if use_mock or not api_key:
        return mock_org_chart_plan(goal, total_agents)
    return await llm_org_chart_plan(goal, api_key, total_agents=total_agents)
