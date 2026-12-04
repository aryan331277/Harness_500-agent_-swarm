"""Path A: LLM-driven planner — calls Groq to generate a DAG from a free-text task.

The planner sends the task to gpt-oss-120b (strong reasoning model) with a
structured JSON schema prompt, parses the returned graph, validates it, and
returns an AGHGraph.  Falls back to the hand_static_plan if the LLM output
is unparseable.

Usage (internal):
    from harness.planning.llm_planner import llm_plan
    graph = await llm_plan(task, api_key, max_nodes=12)
"""
from __future__ import annotations
import asyncio, json, re, textwrap
from ..core.graph import AGHGraph
from ..core.node import Node

_PLANNER_SYSTEM = textwrap.dedent("""
You are a task decomposition expert for an agentic execution harness.
Given a task, produce a directed-acyclic graph (DAG) of subtasks.

RULES:
- 5 to 16 nodes. More nodes for complex, multi-dimensional tasks.
- Each node must have a unique snake_case id.
- task_type must be one of: extraction, classification, reasoning, synthesis, coding, verification, summarization.
- dependencies must be a list of node ids that MUST complete before this node starts.
- The graph must be acyclic (no cycles).
- There must be exactly ONE synthesis node (the final aggregator).
- Mark optional:true for branches that are tangential to the core task.
- Set intent_relevance (0.0-1.0) — low means the branch can be pruned cheaply.
- Set estimated_difficulty (0.0-1.0) per node.
- model_policy: auto|cheap|medium|strong — hint the router.
  - Use cheap for extraction/classification.
  - Use strong for reasoning/synthesis.
  - Use auto otherwise.

OUTPUT: Return ONLY a valid JSON object, no markdown, no explanation:
{
  "task": "<original task string>",
  "nodes": [
    {
      "id": "snake_case_id",
      "description": "What this node does (1 sentence)",
      "task_type": "extraction|classification|reasoning|synthesis|coding|verification|summarization",
      "dependencies": ["id1", "id2"],
      "estimated_difficulty": 0.5,
      "optional": false,
      "intent_relevance": 1.0,
      "verification_required": false,
      "model_policy": "auto",
      "timeout": 60,
      "provides": ["label1"],
      "requires": ["label2"]
    }
  ]
}
""").strip()


def _parse_llm_output(text: str) -> dict:
    """Extract JSON from LLM response, tolerating markdown code fences."""
    # strip ```json ... ``` fences
    text = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()
    # find first { ... } block
    start = text.find("{")
    if start == -1:
        raise ValueError("No JSON object found in LLM response")
    # find matching closing brace
    depth, end = 0, -1
    for i, ch in enumerate(text[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end == -1:
        raise ValueError("Unbalanced braces in LLM response")
    return json.loads(text[start : end + 1])


def _build_graph_from_dict(data: dict) -> AGHGraph:
    """Build and validate an AGHGraph from parsed planner JSON."""
    nodes_raw = data.get("nodes", [])
    if not nodes_raw:
        raise ValueError("LLM returned no nodes")

    # ensure all referenced dep ids exist
    known_ids = {n["id"] for n in nodes_raw}
    for n in nodes_raw:
        n["dependencies"] = [d for d in n.get("dependencies", []) if d in known_ids]
        # clamp floats
        n["estimated_difficulty"] = max(0.0, min(1.0, float(n.get("estimated_difficulty", 0.5))))
        n["intent_relevance"] = max(0.0, min(1.0, float(n.get("intent_relevance", 1.0))))
        n["timeout"] = int(n.get("timeout", 60))
        n["optional"] = bool(n.get("optional", False))
        n["verification_required"] = bool(n.get("verification_required", False))
        # ensure valid task_type
        valid_types = {"extraction", "classification", "reasoning", "synthesis", "coding", "verification", "summarization"}
        if n.get("task_type") not in valid_types:
            n["task_type"] = "extraction"
        # keep only Node fields
        n = {k: v for k, v in n.items() if k in Node.model_fields}

    g = AGHGraph()
    for nd in nodes_raw:
        g.add_node(Node(**{k: v for k, v in nd.items() if k in Node.model_fields}))

    errs = g.validate()
    if errs:
        raise ValueError("LLM graph failed validation: " + "; ".join(errs))
    return g


async def llm_plan(task: str, api_key: str, max_nodes: int = 14,
                   model: str = "openai/gpt-oss-120b",
                   base_url: str = "https://api.groq.com/openai/v1") -> tuple[str, AGHGraph]:
    """Call Groq to generate a DAG for task. Returns (task, graph).

    Falls back to hand_static_plan on any error.
    """
    import httpx
    prompt = (
        f"Task: {task}\n\n"
        f"Decompose this into a DAG of at most {max_nodes} subtask nodes. "
        "Return ONLY the JSON, no explanation."
    )
    last_err = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=90) as c:
                r = await c.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": _PLANNER_SYSTEM},
                            {"role": "user", "content": prompt},
                        ],
                        "max_tokens": 4000,
                        "temperature": 0.2,
                    },
                )
                if r.status_code == 429:
                    wait = 5 * (2 ** attempt)
                    try:
                        import re as _re
                        m_ = _re.search(r"try again in ([\d.]+)s",
                                        r.json().get("error", {}).get("message", ""))
                        if m_:
                            wait = float(m_.group(1)) + 1
                    except Exception:
                        pass
                    await asyncio.sleep(wait)
                    last_err = RuntimeError(f"429 rate limit (attempt {attempt+1})")
                    continue
                r.raise_for_status()
                msg = r.json()["choices"][0]["message"]
                # gpt-oss-120b is a thinking model: reasoning tokens come first,
                # actual output goes into 'content'. If content is empty/truncated,
                # fall back to the 'reasoning' field which often contains the JSON too.
                text = msg.get("content") or msg.get("reasoning", "")
            data = _parse_llm_output(text)
            graph = _build_graph_from_dict(data)
            return task, graph
        except RuntimeError:
            continue  # 429 retry
        except Exception as e:
            last_err = e
            break
    e = last_err or RuntimeError("unknown planner error")
        import warnings
        warnings.warn(f"LLM planner failed ({e}); falling back to hand_static_plan", stacklevel=2)
        from .decomposer import hand_static_plan
        g = AGHGraph()
        for n in hand_static_plan(task):
            g.add_node(n)
        return task, g
