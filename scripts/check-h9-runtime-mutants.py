"""Run named Python runtime mutations on disposable copies."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path("blender_addon/blender_chatgpt_bridge")
SUITE = Path("tests/python/test_h9_runtime_guards.py")
MUTANTS = [
    ("M3", "graph_engine.py", "if failed_undo_steps or restored != before:", "if failed_undo_steps:", "test_revision_verifies_silent_bad_undo"),
    ("M5", "graph_policy.py", "_PROPERTY_TEXT.fullmatch(value)", "_PROPERTY_TEXT.match(value)", "test_property_pattern_consumes_whole_input"),
    ("M10", "path_sandbox.py", "if not target.is_relative_to(self.root / directory):", "if False:", "test_containment_stages_independently"),
    ("M11", "path_sandbox.py", "if info.st_size > max_bytes:", "if False:", "test_oversize_refused_before_read"),
    ("M12", "texture_headers.py", "header.width * header.height <= MAX_PIXELS", "header.width * header.height <= 2 * MAX_PIXELS", "test_pixel_area_independent_of_edge"),
    ("M12c", "texture_headers.py", "1 <= header.width <= edge and 1 <= header.height <= edge", "1 <= header.width and 1 <= header.height", "test_edge_length_independent_of_pixel_area"),
    ("M13", "graph_engine.py", "if len(payload) > MAX_PATCH_BYTES:", "if False:", "test_patch_bytes"),
    ("M14", "graph_engine.py", "if not 1 <= len(operations) <= MAX_OPERATIONS:", "if not operations:", "test_operation_count_before_preparation"),
    ("M15", "path_sandbox.py", "if actual != target or not actual.is_relative_to(self.root / directory):", "if actual != target:", "test_containment_stages_independently"),
]


def run(root, *case):
    return subprocess.run([sys.executable, "-B", str(root / SUITE), *case], cwd=root,
                          capture_output=True, text=True, timeout=30, check=False)


def main():
    report = []
    with tempfile.TemporaryDirectory(prefix="h9-runtime-mutants-") as work:
        root = Path(work)
        shutil.copytree(ROOT / PACKAGE, root / PACKAGE, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "contract", root / "contract")
        (root / SUITE).parent.mkdir(parents=True)
        shutil.copy2(ROOT / SUITE, root / SUITE)
        baseline = run(root)
        if baseline.returncode != 0:
            raise RuntimeError(baseline.stderr)
        for key, file, anchor, change, test in MUTANTS:
            path = root / PACKAGE / file
            original = path.read_text(encoding="utf-8")
            if original.count(anchor) != 1:
                raise RuntimeError(f"{key} mutation anchor is stale or ambiguous")
            try:
                path.write_text(original.replace(anchor, change), encoding="utf-8")
                observed = run(root, f"RuntimeGuards.{test}")
            finally:
                path.write_text(original, encoding="utf-8")
            failure = f"FAIL: {test} " in observed.stderr or f"ERROR: {test} " in observed.stderr
            report.append({"mutant": key, "test": test, "exit": observed.returncode,
                           "detected": observed.returncode == 1 and failure,
                           "output": observed.stderr})
        if run(root).returncode:
            raise RuntimeError("The restored suite diverges from baseline")
    print(json.dumps({"baseline": "pass", "mutants": report}, indent=2))
    return int(not all(item["detected"] for item in report))


if __name__ == "__main__":
    sys.exit(main())
