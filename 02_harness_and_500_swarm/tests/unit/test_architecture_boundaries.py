import os
import json
import pytest
from harness.core.graph import AGHGraph
from harness.core.node import Node
from harness.core.state import NodeStatus
from harness.models.registry import ModelRegistry
from scripts.sync_feature_map import validate_feature_map


def test_core_graph_rejects_cycles():
    """Tier 0 invariant: AGHGraph must strictly reject circular dependencies."""
    g = AGHGraph()
    n1 = Node(id="node_a", dependencies=["node_b"])
    n2 = Node(id="node_b", dependencies=["node_a"])
    g.add_node(n1)
    g.add_node(n2)
    errs = g.validate()
    assert len(errs) > 0
    assert any("cycle" in e.lower() for e in errs)


def test_node_status_enum_values():
    """Tier 0 invariant: NodeStatus enum must preserve terminal and execution states."""
    expected = {"PENDING", "READY", "RUNNING", "SUCCESS", "SKIPPED", "FAILED", "TIMEOUT", "BLOCKED"}
    actual = {s.value for s in NodeStatus}
    assert expected == actual


def test_protected_configs_and_schemas():
    """Tier 1 invariant: Protected models and budgets configs must be valid YAML."""
    reg = ModelRegistry()
    assert "mock-cheap" in reg.models
    assert "cheap_real" in reg.tiers
    assert "lead" in reg.tiers
    assert "swarm" in reg.tiers

    # Verify budgets schema
    import yaml
    budget_cfg = yaml.safe_load(open("configs/budgets.yaml"))
    assert "default_budget" in budget_cfg
    assert "max_tokens" in budget_cfg["default_budget"]


def test_feature_map_integrity():
    """Automation invariant: FEATURE_MAP.json must be valid and sync with codebase."""
    ok, errs = validate_feature_map()
    assert ok, f"Feature map validation failed: {errs}"


def test_agent_skills_exist():
    """Custom skills tailored for the codebase must be present and valid."""
    skills = ["codebase-verification", "pr-language-style", "editorial-writing-style", "lauren-poteto-rules"]
    for s in skills:
        path = os.path.join(".agents", "skills", s, "SKILL.md")
        assert os.path.exists(path), f"Missing skill file: {path}"
        content = open(path, encoding="utf-8").read()
        assert "---" in content
        assert f"name: {s}" in content
