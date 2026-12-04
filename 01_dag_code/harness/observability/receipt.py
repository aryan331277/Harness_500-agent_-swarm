from __future__ import annotations
import json, os, datetime

def save_receipt(runs_dir: str, run_id: str, receipt: dict) -> str:
    os.makedirs(runs_dir, exist_ok=True)
    path = os.path.join(runs_dir, f"{run_id}.json")
    receipt.setdefault("run_id", run_id)
    receipt.setdefault("timestamp", datetime.datetime.utcnow().isoformat() + "Z")
    with open(path, "w") as f:
        json.dump(receipt, f, indent=2)
    return path
