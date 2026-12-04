#!/usr/bin/env python3
"""Agent pre-flight verification script.

Runs static analysis checks, invariant validations, and unit tests to build
trust before code commits.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

def run_step(name: str, cmd: list[str]) -> bool:
    print(f"\n>> [{name}] Running: {' '.join(cmd)}")
    t0 = time.time()
    res = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, encoding="utf-8", errors="replace")
    elapsed = round(time.time() - t0, 2)
    if res.returncode == 0:
        print(f"[PASS] [{name}] in {elapsed}s")
        return True
    else:
        print(f"[FAIL] [{name}] in {elapsed}s")
        if res.stdout:
            print("Output:\n" + res.stdout.strip())
        if res.stderr:
            print("Errors:\n" + res.stderr.strip())
        return False

def main():
    print("=" * 60)
    print("Agent Pre-Flight & Trust Verification Suite")
    print("=" * 60)

    steps = [
        ("Environment Doctor", [sys.executable, "-m", "cli.main", "doctor"]),
        ("Feature Map Sync", [sys.executable, "scripts/sync_feature_map.py"]),
        ("CLI Automated Verify", [sys.executable, "-m", "cli.main", "verify", "--json"]),
        ("Unit Test Suite", [sys.executable, "-m", "pytest", "-q"]),
    ]

    all_passed = True
    for name, cmd in steps:
        if not run_step(name, cmd):
            all_passed = False
            break

    print("\n" + "=" * 60)
    if all_passed:
        print("[SUCCESS] All Pre-Flight Trust Checks PASSED. Codebase is healthy & ready.")
        sys.exit(0)
    else:
        print("[FAILED] Pre-Flight Verification FAILED. Please resolve errors before proceeding.")
        sys.exit(1)

if __name__ == "__main__":
    main()
