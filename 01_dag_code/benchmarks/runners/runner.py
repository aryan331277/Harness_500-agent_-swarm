"""Baseline runners B1-B5 via CLI strategies (thin wrapper for programmatic use)."""
from __future__ import annotations
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from cli.main import _run
STRATEGIES = ["sequential", "parallel", "static", "optimized", "adaptive"]

async def run_strategy(task: str, strategy: str, mock=True):
    assert strategy in STRATEGIES
    await _run(task, strategy, mock, 4, None, "naive")
