"""Verify that the P1 behavioral tests detect mutations in isolated copies."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path.cwd()
blender = sys.argv[1]
cases = [
    ("direction loses edge sign symmetry", "selection.py", "dot = np.abs(dot)", "dot = dot",
     'criterion("direction", axis="+z")'),
    ("count guard removed", "selection.py", 'if expected is not None and not expected["min"]',
     'if False and expected is not None and not expected["min"]', "Expected REVISION_CONFLICT"),
    ("source visibility rollback lost", "mesh_transaction.py",
     'journal.rollback_with(source.name, lambda: setattr(source, "hide_viewport", viewport))',
     'pass  # mutant', "assert state() == before"),
]
for label, filename, old, new, expected in cases:
    with tempfile.TemporaryDirectory(prefix="p1-mutant-", dir=root / ".tmp") as scratch:
        scratch = Path(scratch)
        shutil.copytree(root / "blender_addon", scratch / "blender_addon", ignore=shutil.ignore_patterns("__pycache__"))
        (scratch / "blender_tests").mkdir()
        shutil.copy2(root / "blender_tests/h8_core_test.py", scratch / "blender_tests")
        path = scratch / "blender_addon/blender_chatgpt_bridge" / filename
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == 1, label
        path.write_text(text.replace(old, new), encoding="utf-8")
        result = subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1",
                                 "--python", str(scratch / "blender_tests/h8_core_test.py")],
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == 1 and expected in result.stdout + result.stderr, (label, result.stdout, result.stderr)
        print("DETECTED " + label, flush=True)
