"""Standalone runner for the 6-capability AGH evaluation & counterfactual suite."""
from __future__ import annotations

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from evals.counterfactual import run_counterfactual_suite


def main() -> None:
    task = sys.argv[1] if len(sys.argv) > 1 else "Compare vLLM, SGLang and TensorRT-LLM for LLM inference"
    rep = asyncio.run(run_counterfactual_suite(task=task, mock=True))
    out_dir = os.path.join(os.path.dirname(__file__), "results")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "counterfactual_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=2)
    print(f"Saved counterfactual evaluation report -> {out_path}")
    print("Pareto Frontier:", rep["tradeoffs"]["pareto_frontier"])
    print("Best Balance:", rep["tradeoffs"]["best_balance"])


if __name__ == "__main__":
    main()
