"""Verify the focused B1 regression oracle in throwaway Blender source copies."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
CASES = (
    ("open ring", "len(points) < 3 or not spline.use_cyclic_u", "len(points) < 3", "test_require_closed_nonempty_ring"),
    ("zero area", "abs(area) <= tolerance ** 2", "False", "test_area_and_coincident_points"),
    ("duplicate point", "(a - b).length <= tolerance", "False", "test_area_and_coincident_points"),
    ("contour clearance", "<= tolerance + margin:", "<= 0:", "test_contour_clearance"),
    ("cubic hull", "(p - a - chord * t).length <= tolerance", "True", "test_cubic_hull_and_recursion"),
    ("recursion depth", "depth == _SVG_MAX_SUBDIVISIONS", "depth == 12", "test_cubic_hull_and_recursion"),
    ("ring point budget", "len(ring) > _SVG_MAX_RING_POINTS", "False", "test_cubic_hull_and_recursion"),
    ("sweep edge budget", "len(entries) > _SVG_MAX_SWEEP_EDGES", "False", "test_sweep_budgets"),
    ("sweep pair budget", "comparisons > _SVG_MAX_SWEEP_PAIRS", "False", "test_sweep_budgets"),
    ("finite volume", "not math.isfinite(volume) or volume", "volume", "test_relative_and_absolute_volume_floor"),
    ("absolute volume floor", "max(1e-18, math.prod(span)*1e-10)", "math.prod(span)*1e-10", "test_relative_and_absolute_volume_floor"),
    ("relative volume floor", "max(1e-18, math.prod(span)*1e-10)", "1e-18", "test_relative_and_absolute_volume_floor"),
)


def main():
    blender = os.environ.get("BLENDER_BIN")
    if not blender:
        raise SystemExit("Set BLENDER_BIN to Blender.")
    with TemporaryDirectory(prefix="typography-b1-guards-") as directory:
        work = Path(directory)
        shutil.copytree(ROOT / "blender_addon", work / "blender_addon",
                        ignore=shutil.ignore_patterns("__pycache__"))
        suite = work / "blender_tests" / "typography_guards_test.py"
        suite.parent.mkdir()
        shutil.copyfile(ROOT / "blender_tests" / suite.name, suite)
        target = work / "blender_addon/blender_chatgpt_bridge/operations/typography.py"
        source = target.read_text(encoding="utf-8")
        env = dict(os.environ, BLENDER_USER_RESOURCES=str(work / "profile"), PYTHONDONTWRITEBYTECODE="1")

        def run():
            return subprocess.run([blender, "--background", "--factory-startup", "--disable-autoexec",
                                   "--python-exit-code", "1", "--python", str(suite)],
                                  cwd=work, env=env, capture_output=True, text=True, timeout=30)

        baseline = run()
        assert baseline.returncode == 0, baseline.stderr
        for label, anchor, mutation, test in CASES:
            assert source.count(anchor) == 1, label
            target.write_text(source.replace(anchor, mutation), encoding="utf-8")
            outcome = run()
            expected = (f"ERROR: {test}", "ZeroDivisionError: float division by zero") if label == "duplicate point" else (f"FAIL: {test}",)
            assert outcome.returncode == 1 and all(marker in outcome.stderr for marker in expected), outcome.stderr
            print(f"KILLED {label} by {test}", flush=True)
        print(f"PASS {len(CASES)} focused B1 mutations")


if __name__ == "__main__":
    main()
