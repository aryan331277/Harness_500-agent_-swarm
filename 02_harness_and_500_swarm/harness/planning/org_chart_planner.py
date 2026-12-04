"""Org Chart Lead Planner: Turns a goal into a 5-department AI agent team.

Inspired by the Team Lead (Grok) + Swarm Staff (Kimi / Groq 20B) paradigm:
  - 1 Team Lead (reasoning model)
  - 5 Departments: research, data, build, qa, editorial
  - Headcount distributed across departments
  - Clean role cards and artifact handoffs
"""
from __future__ import annotations
import json, math, os, re, textwrap
from typing import Dict, Any, List
from ..core.graph import AGHGraph
from ..core.node import Node

_ORG_CHART_SYSTEM = textwrap.dedent("""
You are a Team Lead AI (like Grok Lead) managing a large team of specialized AI agents.
Given a high-level goal, you must design an Org Chart with 5 departments:
  1. research: gathers raw source profiles and factual claims
  2. data: normalizes, cleans, and structures data into a master table
  3. build: scores, computes logic, and builds visualizations/code
  4. qa: independently fact-checks claims, flags discrepancies, and bounces invalid claims back
  5. editorial: weaves verified facts into the final deliverable

RULES:
- Distribute the total headcount (e.g. 300 seats) across the 5 departments based on task needs.
- Decompose the work into concrete execution nodes with strict handoff contracts.
- research hands off to data.
- data hands off to build and qa.
- build hands off to qa.
- qa verifies build & data outputs.
- editorial synthesizes verified work into the final output.
- Nodes must form a valid Directed Acyclic Graph (DAG).
- Return ONLY valid JSON with no markdown wrapping.

OUTPUT JSON FORMAT:
{
  "goal": "<original goal string>",
  "headcount_allocation": {
    "research": 90,
    "data": 60,
    "build": 70,
    "qa": 50,
    "editorial": 30
  },
  "nodes": [
    {
      "id": "research_batch_1",
      "department": "research",
      "description": "Extract features and raw specs for target entities",
      "task_type": "extraction",
      "dependencies": [],
      "model_policy": "swarm",
      "estimated_difficulty": 0.4,
      "optional": false,
      "verification_required": false,
      "headcount": 45,
      "provides": ["raw_profiles"],
      "requires": []
    },
    ...
  ]
}
""").strip()


def build_micro_agent_swarm(goal: str, total_agents: int = 160, entities: list[str] | None = None) -> tuple[dict, AGHGraph]:
    """Builds a true micro-agent swarm with 100-300 discrete agent nodes."""
    base_pool = [re.sub(r'[^a-z0-9_]', '_', str(e).lower()) for e in (entities or []) if str(e).strip()]
    if not base_pool:
        base_pool = [f"subsystem_module_{i+1}" for i in range(30)]

    num_fixed_editorial = max(2, min(10, total_agents // 18))
    num_fixed_build = max(2, min(10, total_agents // 18))
    needed_tools = max(5, (total_agents - (num_fixed_editorial + num_fixed_build)) // 4)

    expanded_pool = list(base_pool)
    aspects = ["core", "protocol", "engine", "service", "adapter", "cache", "pipeline", "router", "telemetry"]
    idx = 0
    while len(expanded_pool) < needed_tools:
        orig = base_pool[idx % len(base_pool)]
        cycle = idx // len(base_pool)
        aspect = aspects[cycle % len(aspects)]
        round_num = cycle // len(aspects)
        suffix = f"_{round_num + 1}" if round_num > 0 else ""
        variant = f"{orig}_{aspect}{suffix}"
        if variant not in expanded_pool:
            expanded_pool.append(variant)
        idx += 1

    selected = expanded_pool[:needed_tools]
    assigned_workers = len(selected) * 4
    remaining = max(4, total_agents - assigned_workers)
    num_build = max(2, remaining // 2)
    num_editorial = max(2, remaining - num_build)

    g = AGHGraph()
    # 1. Research Nodes (2 per component)
    r_nodes = []
    for t in selected:
        name = t.replace('_', ' ').title()
        n1 = Node(
            id=f"research_specs_{t}",
            department="research",
            description=f"Extract technical specifications, architecture patterns, and design contracts for {name} ({goal})",
            task_type="extraction",
            model_policy="swarm",
            model_assigned="openai/gpt-oss-20b",
            estimated_difficulty=0.3,
            max_retries=2,
            provides=[f"specs_{t}"]
        )
        n2 = Node(
            id=f"research_invariants_{t}",
            department="research",
            description=f"Extract operational invariants, edge cases, and performance constraints for {name} ({goal})",
            task_type="extraction",
            model_policy="swarm",
            model_assigned="openai/gpt-oss-20b",
            estimated_difficulty=0.3,
            max_retries=2,
            provides=[f"invariants_{t}"]
        )
        g.add_node(n1)
        g.add_node(n2)
        r_nodes.extend([n1.id, n2.id])

    # 2. Data Nodes (1 per component)
    d_nodes = []
    for t in selected:
        name = t.replace('_', ' ').title()
        dn = Node(
            id=f"data_clean_{t}",
            department="data",
            description=f"Normalize data contracts, schemas, and interface models for {name}",
            task_type="classification",
            dependencies=[f"research_specs_{t}", f"research_invariants_{t}"],
            model_policy="swarm",
            model_assigned="openai/gpt-oss-20b",
            estimated_difficulty=0.35,
            max_retries=2,
            provides=[f"row_{t}"],
            requires=[f"specs_{t}", f"invariants_{t}"]
        )
        g.add_node(dn)
        d_nodes.append(dn.id)

    # 3. QA Nodes (1 per component)
    qa_nodes = []
    for t in selected:
        name = t.replace('_', ' ').title()
        qn = Node(
            id=f"qa_audit_{t}",
            department="qa",
            description=f"Independently audit data contracts and invariant logic for {name}; reject invalid specs",
            task_type="verification",
            dependencies=[f"data_clean_{t}"],
            model_policy="swarm",
            model_assigned="openai/gpt-oss-20b",
            estimated_difficulty=0.45,
            max_retries=2,
            provides=[f"verified_{t}"],
            requires=[f"row_{t}"]
        )
        g.add_node(qn)
        qa_nodes.append(qn.id)

    # 4. Build Nodes
    b_nodes = []
    step = max(1, len(qa_nodes) // num_build)
    for i in range(num_build):
        chunk = qa_nodes[i * step : (i + 1) * step] or qa_nodes[:2]
        bn = Node(
            id=f"build_module_cluster_{i+1}",
            department="build",
            description=f"Synthesize verified core implementation logic and integration contracts for cluster {i+1}",
            task_type="coding",
            dependencies=chunk,
            model_policy="swarm",
            model_assigned="openai/gpt-oss-20b",
            estimated_difficulty=0.4,
            max_retries=2,
            provides=[f"build_cluster_{i+1}"]
        )
        g.add_node(bn)
        b_nodes.append(bn.id)

    # 5. Editorial Nodes
    e_nodes = []
    e_step = max(1, len(b_nodes) // num_editorial)
    for j in range(num_editorial):
        chunk = b_nodes[j * e_step : (j + 1) * e_step] or b_nodes[:2]
        en = Node(
            id=f"editorial_chapter_{j+1}",
            department="editorial",
            description=f"Author architectural documentation and educational wiki chapter for section {j+1}",
            task_type="synthesis",
            dependencies=chunk,
            model_policy="lead",
            model_assigned="openai/gpt-oss-120b",
            estimated_difficulty=0.7,
            max_retries=2,
            provides=[f"editorial_chapter_{j+1}"]
        )
        g.add_node(en)
        e_nodes.append(en.id)

    actual_count = len(g.nodes)
    brief = {
        "goal": goal,
        "swarm_mode": "micro_agent_fan_out",
        "total_active_agents": actual_count,
        "headcount_allocation": {
            "research": len(r_nodes),
            "data": len(d_nodes),
            "qa": len(qa_nodes),
            "build": len(b_nodes),
            "editorial": len(e_nodes)
        },
        "monitored_entities": selected
    }
    return brief, g


def mock_org_chart_plan(goal: str, total_agents: int = 300) -> tuple[dict, AGHGraph]:
    """Generate a realistic 5-department swarm DAG. If total_agents >= 30, generates true item-level swarm."""
    if total_agents >= 30:
        return build_micro_agent_swarm(goal, total_agents)

    # Compact fallback for small tests
    scale = total_agents / 300.0
    r_seats = max(1, int(round(90 * scale)))
    d_seats = max(1, int(round(60 * scale)))
    b_seats = max(1, int(round(70 * scale)))
    q_seats = max(1, int(round(50 * scale)))
    e_seats = max(1, total_agents - (r_seats + d_seats + b_seats + q_seats))

    brief = {
        "goal": goal,
        "headcount_allocation": {
            "research": r_seats,
            "data": d_seats,
            "build": b_seats,
            "qa": q_seats,
            "editorial": e_seats,
        },
        "role_cards": {
            "research": {"owns": "profiles", "hands_off": "raw profiles -> data"},
            "data": {"owns": "master table", "hands_off": "clean table -> build, qa"},
            "build": {"owns": "score + viz", "hands_off": "dashboard, deck -> qa"},
            "qa": {"owns": "truth", "hands_off": "pass / bounce back"},
            "editorial": {"owns": "the story", "hands_off": "final report -> lead"},
        }
    }

    g = AGHGraph()
    g.add_node(Node(
        id="research_discovery_batch1",
        department="research",
        description=f"Gather raw entity profiles, specs, and metrics for: {goal}",
        task_type="extraction",
        dependencies=[],
        model_policy="swarm",
        headcount=r_seats // 2,
        estimated_difficulty=0.35,
        provides=["raw_profiles_1"],
        requires=[]
    ))
    g.add_node(Node(
        id="research_discovery_batch2",
        department="research",
        description=f"Gather secondary market pricing, adoption metrics, and sources for: {goal}",
        task_type="extraction",
        dependencies=[],
        model_policy="swarm",
        headcount=r_seats - (r_seats // 2),
        estimated_difficulty=0.45,
        provides=["raw_profiles_2"],
        requires=[]
    ))
    g.add_node(Node(
        id="data_normalization",
        department="data",
        description="Normalize, deduplicate, and compile clean master dataset from research batches",
        task_type="classification",
        dependencies=["research_discovery_batch1", "research_discovery_batch2"],
        model_policy="swarm",
        headcount=d_seats,
        estimated_difficulty=0.4,
        provides=["master_table"],
        requires=["raw_profiles_1", "raw_profiles_2"]
    ))
    g.add_node(Node(
        id="build_scoring_engine",
        department="build",
        description="Compute ranking algorithms, cost-benefit formulas, and feature scores",
        task_type="coding",
        dependencies=["data_normalization"],
        model_policy="swarm",
        headcount=b_seats // 2,
        estimated_difficulty=0.6,
        verification_required=True,
        provides=["ranked_scores"],
        requires=["master_table"]
    ))
    g.add_node(Node(
        id="build_visualization",
        department="build",
        description="Generate interactive dashboard specs and structured comparative charts",
        task_type="coding",
        dependencies=["data_normalization"],
        model_policy="swarm",
        headcount=b_seats - (b_seats // 2),
        estimated_difficulty=0.5,
        verification_required=True,
        provides=["dashboard_spec"],
        requires=["master_table"]
    ))
    g.add_node(Node(
        id="qa_independent_audit",
        department="qa",
        description="Verify factual claims and numeric metrics against source data; bounce hallucinations back",
        task_type="verification",
        dependencies=["data_normalization", "build_scoring_engine", "build_visualization"],
        model_policy="swarm",
        headcount=q_seats,
        estimated_difficulty=0.65,
        verification_required=True,
        provides=["verified_claims"],
        requires=["master_table", "ranked_scores", "dashboard_spec"]
    ))
    g.add_node(Node(
        id="editorial_synthesis",
        department="editorial",
        description="Produce executive ranked report, presentation deck narrative, and ship-ready bundle",
        task_type="synthesis",
        dependencies=["qa_independent_audit"],
        model_policy="lead",
        headcount=e_seats,
        estimated_difficulty=0.8,
        provides=["final_ship_bundle"],
        requires=["verified_claims"]
    ))
    return brief, g


async def llm_org_chart_plan(goal: str, api_key: str | list[str] | None = None, total_agents: int = 300,
                             model: str = "openai/gpt-oss-120b",
                             base_url: str = "https://api.groq.com/openai/v1") -> tuple[dict, AGHGraph]:
    """Call Groq reasoning model as Team Lead to design org chart & agent swarm graph."""
    import asyncio
    from ..models.client import GroqClient

    # For massive agent swarms (50-300 agents), have Team Lead pick targets and fan out to micro-agent swarm
    if total_agents >= 50:
        try:
            lead_prompt = (
                f"Goal: {goal}\n\n"
                f"We are deploying a massive agent swarm of {total_agents} agents across 5 departments.\n"
                "Extract or propose a list of 20 to 40 specific tools, entities, or sub-topics to research and map.\n"
                "Return ONLY a JSON list of strings (slugified snake_case names), e.g. [\"cursor\", \"devin\", ...]."
            )
            client = GroqClient(api_key=api_key, base_url=base_url)
            text, _, _ = await client.generate(
                [{"role": "system", "content": "You are the Team Lead planning targets for an agent swarm. Output ONLY a JSON array."},
                 {"role": "user", "content": lead_prompt}],
                model=model, max_tokens=1000
            )
            cleaned = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()
            start = cleaned.find("[")
            end = cleaned.rfind("]")
            if start != -1 and end != -1:
                entities = json.loads(cleaned[start:end+1])
                if isinstance(entities, list) and len(entities) >= 5:
                    clean_entities = [re.sub(r'[^a-z0-9_]', '_', str(e).lower()) for e in entities]
                    return build_micro_agent_swarm(goal, total_agents, entities=clean_entities)
        except Exception:
            pass
        return build_micro_agent_swarm(goal, total_agents)

    # For small graphs (< 50 nodes), plan discrete batch nodes
    prompt = (
        f"Goal: {goal}\n\n"
        f"Total Swarm Headcount Target: {total_agents} agents across 5 departments.\n"
        "Design the org chart and task DAG. Return ONLY JSON matching schema."
    )
    last_err = None
    client = GroqClient(api_key=api_key, base_url=base_url)
    for attempt in range(3):
        try:
            messages = [
                {"role": "system", "content": _ORG_CHART_SYSTEM},
                {"role": "user", "content": prompt},
            ]
            text, _, _ = await client.generate(messages, model=model, max_tokens=4000)

            # parse JSON
            cleaned = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start == -1 or end == -1:
                raise ValueError("No JSON found in Lead response")
            data = json.loads(cleaned[start:end+1])

            nodes_raw = data.get("nodes", [])
            if not nodes_raw:
                raise ValueError("No nodes returned in org chart")

            g = AGHGraph()
            known_ids = {n.get("id") for n in nodes_raw if "id" in n}
            for nd in nodes_raw:
                nd["dependencies"] = [d for d in nd.get("dependencies", []) if d in known_ids]
                # Default model policy mapping
                if nd.get("department") in ("editorial", "planning"):
                    nd.setdefault("model_policy", "lead")
                else:
                    nd.setdefault("model_policy", "swarm")
                clean_fields = {k: v for k, v in nd.items() if k in Node.model_fields}
                g.add_node(Node(**clean_fields))

            errs = g.validate()
            if errs:
                raise ValueError("Org chart graph validation failed: " + "; ".join(errs))

            brief = {
                "goal": goal,
                "headcount_allocation": data.get("headcount_allocation", {}),
                "lead_notes": "Successfully planned via Groq Team Lead."
            }
            return brief, g
        except Exception as e:
            last_err = e
            await asyncio.sleep(2)

    return mock_org_chart_plan(goal, total_agents)
