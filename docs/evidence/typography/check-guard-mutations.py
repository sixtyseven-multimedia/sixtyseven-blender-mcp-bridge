"""Verify isolated mutations of the typography guards against targeted tests."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
CASES = (
    ("svg-active-document", "svg_preflight.py", 'if re.search(r"<!|<\\?(?!xml\\s)|\\x00", text, re.I):',
     'if False:', "test_resource_references_and_active_content"),
    ("svg-shape-limit", "svg_preflight.py", "if paths > 64 or segments > MAX_SEGMENTS:",
     "if segments > MAX_SEGMENTS:", "test_structural_limits"),
    ("svg-segment-budget", "svg_preflight.py", "MAX_SEGMENTS = 3000",
     "MAX_SEGMENTS = 6000", "test_structural_limits"),
    ("text-length-limit", "typography_validation.py", "if len(body) > 64:",
     "if len(body) > 128:", "test_normalization_and_text_limits"),
    ("font-restriction", "font_inspection.py", "if flags & 0x0002 or flags & 0x0200:",
     "if False:", "test_restricted_and_bitmap_only_embedding"),
    ("font-glyph-coverage", "font_inspection.py", "    if missing:",
     "    if False:", "test_format_12_mapping_and_missing_glyph"),
)
with TemporaryDirectory(prefix="typography-mutants-") as directory:
    work = Path(directory)
    source = work / "blender_addon" / "blender_chatgpt_bridge"
    shutil.copytree(ROOT / "blender_addon" / "blender_chatgpt_bridge", source,
                    ignore=shutil.ignore_patterns("__pycache__"))
    tests = work / "tests" / "python"
    tests.mkdir(parents=True)
    for name in ("test_typography.py", "test_typography_fonts.py"):
        shutil.copyfile(ROOT / "tests" / "python" / name, tests / name)
    baseline = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", str(tests)],
                              capture_output=True, text=True, timeout=30)
    assert baseline.returncode == 0, baseline.stderr
    for label, file, anchor, replace, test in CASES:
        path = source / file
        original = path.read_text(encoding="utf-8")
        assert original.count(anchor) == 1, label
        path.write_text(original.replace(anchor, replace), encoding="utf-8")
        try:
            outcome = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", str(tests), "-k", test],
                                     capture_output=True, text=True, timeout=30)
            assert outcome.returncode == 1 and f"FAIL: {test}" in outcome.stderr, outcome.stderr
            print(f"KILLED {label} by {test}")
        finally:
            path.write_text(original, encoding="utf-8")
print("PASS", len(CASES), "targeted mutations")
