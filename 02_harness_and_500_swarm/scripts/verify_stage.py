"""Automated Verification and Targeted Repair Stage for Autonomous Swarm Codebase.

Executes local AST checks, import smoke tests, and zero-mock pytest test suite.
If any test fails or module fails to import, performs targeted repair iterations
without inflating the primary 500-agent counter.
"""
from __future__ import annotations
import ast, asyncio, json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

DEPS = (
    "Use ONLY the Python standard library, numpy, scipy, pydantic, fastapi and httpx. "
    "Do NOT import astropy, healpy, kafka, boto3, pyarrow, requests or any other package; "
    "implement what you need directly."
)

def detect_mocks(code: str) -> list[str]:
    violations = []
    try:
        tree = ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "mock" in alias.name.lower():
                        violations.append(f"import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if "mock" in mod.lower():
                    violations.append(f"from {mod} import ...")
                for alias in node.names:
                    if "mock" in alias.name.lower() or alias.name in ("MagicMock", "patch", "Mock"):
                        violations.append(f"from {mod} import {alias.name}")
    except Exception:
        matches = re.findall(r'\b(unittest\.mock|MagicMock|patch|from unittest import mock)\b', code)
        violations.extend(matches)
    return list(set(violations))

def write_build_tree(build_dir: Path, files: dict[str, str]):
    if build_dir.exists():
        shutil.rmtree(build_dir, ignore_errors=True)
    build_dir.mkdir(parents=True, exist_ok=True)

    for fpath, code in files.items():
        dst = build_dir / fpath
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(code)

    # Ensure all package directories have __init__.py
    pkg_root = build_dir / "src" / "astrogrid"
    pkg_root.mkdir(parents=True, exist_ok=True)
    (pkg_root / "__init__.py").write_text('"""AstroGrid Core."""\n__version__ = "1.0.0"\n', encoding="utf-8")
    for sub in ("core", "engines", "models", "routers", "services"):
        sub_dir = pkg_root / sub
        sub_dir.mkdir(parents=True, exist_ok=True)
        (sub_dir / "__init__.py").write_text("", encoding="utf-8")

def run_local_pytest(build_dir: Path, timeout: int = 120) -> tuple[bool, str, list[str]]:
    """Runs pytest with -rfE -v --tb=short. Returns (success, stdout, failed_files)."""
    test_dir = build_dir / "tests" / "unit"
    if not test_dir.exists():
        return False, "tests/unit directory not found", []

    env = dict(os.environ)
    env["PYTHONPATH"] = str(build_dir / "src")
    try:
        res = subprocess.run(
            [sys.executable, "-m", "pytest", str(test_dir), "-rfE", "-v", "--tb=short"],
            cwd=str(build_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        stdout = res.stdout.strip() or res.stderr.strip()
        failed_files = []
        for line in stdout.splitlines():
            m = re.match(r'^(?:FAILED|ERROR)\s+([^\s:]+\.py)(?:::(\S+))?', line)
            if not m:
                continue
            path = m.group(1).replace("\\", "/")
            test_id = m.group(2) or ""
            sm = re.search(r'test_import_cleanly\[([^\]]+)\]', test_id)
            if path.endswith("test_import_smoke.py"):
                if sm:  # repair the module that failed to import, not the smoke test
                    failed_files.append("src/" + sm.group(1).replace(".", "/") + ".py")
            else:
                failed_files.append(path)
        failed_files = list(set(failed_files))
        return (res.returncode == 0), stdout, failed_files
    except subprocess.TimeoutExpired:
        return False, f"Pytest timed out after {timeout}s", []
    except Exception as e:
        return False, f"Pytest execution error: {e}", []

async def verify_and_repair(
    generated_files: dict[str, str],
    manifest: list[dict],
    client,
    sem: asyncio.Semaphore,
    max_repair_cycles: int = 2
) -> dict:
    """Verifies generated codebase and performs targeted repairs on failing files."""
    build_dir = ROOT_DIR / "build_output"
    print("\n" + "=" * 85)
    print(">> [PRE-QA VERIFY & REPAIR] Running Local Automated Verification on Codebase...")
    print("=" * 85)

    repaired_count = 0

    for cycle in range(max_repair_cycles + 1):
        # 1. Write current files to build directory
        write_build_tree(build_dir, generated_files)

        # 2. Run pytest
        success, stdout, failed_tests = run_local_pytest(build_dir, timeout=120)

        # 3. Check for mock violations in tests
        mock_violations = {}
        for fpath, code in generated_files.items():
            if fpath.startswith("tests/") and fpath.endswith(".py"):
                m_list = detect_mocks(code)
                if m_list:
                    mock_violations[fpath] = m_list

        print(f"\n[Verify Cycle {cycle+1}/{max_repair_cycles+1}] Pytest Success: {success} | Failed Files: {len(failed_tests)} | Mock Violations: {len(mock_violations)}")

        if success and not mock_violations:
            print("[PRE-QA VERIFY] Codebase is 100% GREEN! All tests pass with zero mocks.")
            return {
                "green": True,
                "pytest_output": stdout,
                "repaired_count": repaired_count,
                "failed_tests": []
            }

        if cycle == max_repair_cycles:
            # Reached max repair cycles
            print(f"[PRE-QA VERIFY] Reached max repair cycles. Tests green: {success}.")
            return {
                "green": (success and not mock_violations),
                "pytest_output": stdout,
                "repaired_count": repaired_count,
                "failed_tests": failed_tests
            }

        # 4. Perform targeted repairs on failing tests or mock violations
        repair_targets = list(set(failed_tests + list(mock_violations.keys())))
        print(f"[PRE-QA REPAIR] Repairing {len(repair_targets)} targets...")

        for target in repair_targets:
            # Normalize target path
            norm_target = target
            for k in generated_files:
                if k.endswith(target) or target.endswith(k):
                    norm_target = k
                    break

            # Safety guard: only repair files that genuinely exist in generated_files
            if norm_target not in generated_files:
                continue

            current_code = generated_files.get(norm_target, "")
            
            # Find relevant error snippet from stdout
            error_snippet = "Test failed in pytest execution"
            for block in stdout.split("___"):
                if target in block or norm_target in block:
                    error_snippet = block[:1000]
                    break

            mock_note = f"\nPrinciple 1 Violation: You imported mocks: {mock_violations.get(norm_target, [])}. Strictly forbidden: unittest.mock, MagicMock, patch." if norm_target in mock_violations else ""

            # Find matching engine for context if it's a test file
            engine_context = ""
            if norm_target.startswith("tests/unit/test_") and not norm_target.endswith("test_import_smoke.py"):
                engine_slug = norm_target.replace("tests/unit/test_", "").replace(".py", "")
                engine_fpath = f"src/astrogrid/engines/{engine_slug}.py"
                if engine_fpath in generated_files:
                    engine_context = f"\nUnderlying Engine Implementation ({engine_fpath}):\n```python\n{generated_files[engine_fpath][:1000]}\n```"

            repair_prompt = [
                {
                    "role": "system",
                    "content": (
                        "You are an expert Autonomous Systems Repair Agent. "
                        f"You must fix the file '{norm_target}' so that pytest passes completely.\n"
                        f"DEPENDENCY RULE: {DEPS}\n"
                        "STRICT REQUIREMENTS:\n"
                        "- ZERO MOCKS: Do NOT import unittest.mock, MagicMock, patch.\n"
                        "- Ensure all imported functions/classes exist in the corresponding engine/model.\n"
                        "- Output ONLY valid Python code inside ```python code block."
                    )
                },
                {
                    "role": "user",
                    "content": (
                        f"File: '{norm_target}'\n"
                        f"Current Code:\n```python\n{current_code}\n```\n"
                        f"Pytest Failure Traceback:\n```\n{error_snippet}\n```{mock_note}{engine_context}\n\n"
                        "Provide the corrected, complete, working file code now:"
                    )
                }
            ]

            try:
                res = await client.generate(repair_prompt, model="qwen/qwen3.8-27b", max_tokens=2200)
                raw_out = res[0]
                clean = re.sub(r"^```(?:python)?\s*\n?", "", raw_out.strip())
                clean = re.sub(r"\n?```\s*$", "", clean).strip()

                # Validate syntax and mocks
                ast.parse(clean)
                if not detect_mocks(clean) and len(clean) > 40:
                    generated_files[norm_target] = clean
                    repaired_count += 1
                    print(f"       └─ [REPAIRED] {norm_target}")
            except Exception as e:
                print(f"       └─ [REPAIR FAILED] {norm_target}: {e}")

    # Final run
    write_build_tree(build_dir, generated_files)
    final_success, final_stdout, final_failed = run_local_pytest(build_dir, timeout=120)
    return {
        "green": final_success,
        "pytest_output": final_stdout,
        "repaired_count": repaired_count,
        "failed_tests": final_failed
    }
