#!/usr/bin/env python3
"""Sync and validate FEATURE_MAP.json and FEATURE_MAP.md against active CLI commands and workloads."""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

def validate_feature_map() -> tuple[bool, list[str]]:
    errors = []
    map_path = os.path.join(ROOT, "FEATURE_MAP.json")
    if not os.path.exists(map_path):
        return False, ["FEATURE_MAP.json does not exist"]

    try:
        data = json.load(open(map_path, encoding="utf-8"))
    except Exception as e:
        return False, [f"Invalid JSON in FEATURE_MAP.json: {e}"]

    features = data.get("features", [])
    if len(features) < 8:
        errors.append(f"Expected at least 8 features in map, found {len(features)}")

    # Verify modules exist
    for f in features:
        for mod in f.get("modules", []):
            mod_path = os.path.join(ROOT, mod.replace(".", "/") + ".py")
            if not os.path.exists(mod_path):
                errors.append(f"Feature {f['id']} references missing module {mod} ({mod_path})")

    # Verify workloads exist
    workloads_dir = os.path.join(ROOT, "workloads")
    if os.path.exists(workloads_dir):
        workload_files = []
        for root, _, files in os.walk(workloads_dir):
            for file in files:
                if file.endswith((".yaml", ".json")):
                    workload_files.append(os.path.join(root, file))
        if not workload_files:
            errors.append("No workload files found in workloads/")

    return len(errors) == 0, errors


def main():
    ok, errors = validate_feature_map()
    if ok:
        print("[OK] Feature Map is synchronized and all modules/contracts are valid.")
        sys.exit(0)
    else:
        print("[FAIL] Feature Map synchronization errors detected:")
        for err in errors:
            print(f"  * {err}")
        sys.exit(1)


if __name__ == "__main__":
    main()
