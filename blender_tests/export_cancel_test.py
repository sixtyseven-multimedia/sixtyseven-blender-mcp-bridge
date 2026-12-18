"""cancel_export never deletes anything it did not create, and leaves finished exports alone (audit 849)."""
import json
import sys
import tempfile
from pathlib import Path

import bpy  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch  # noqa: E402
from blender_chatgpt_bridge import export_io  # noqa: E402

tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
ctx = BridgeContext(str(root), str(root))
checks = []


def ok(cond, label):
    if not cond:
        raise AssertionError(label)
    checks.append(label)


def export(name, state):
    folder = root / "exports" / name
    folder.mkdir(parents=True)
    (folder / "progress.json").write_text(json.dumps(dict(name=name, state=state, format="png", done=1, total=1)))
    return folder


# A finished export with a user directory that happens to start with ".work-": untouched.
done = export("Complete", "done")
notes = done / ".work-notes"
notes.mkdir()
(notes / "sentinel.txt").write_text("unrelated notes")
dispatch("cancel_export", {"name": "Complete"}, ctx)
ok((notes / "sentinel.txt").exists(), "cancelling a finished export removes nothing")

# Scratch directories are only removed when the worker marked them, whatever the state.
failed = export("Failed", "failed")
foreign = failed / ".work-notes"
foreign.mkdir()
(foreign / "keep.txt").write_text("x")
own = failed / ".work-abc123"
own.mkdir()
export_io.mark_work(own)
(own / "frame.tmp").write_text("scratch")
export_io.clean_work(failed)
ok((foreign / "keep.txt").exists(), "a directory without the worker's marker is never removed")
ok(not own.exists(), "the worker's own marked scratch directory is removed")

print(f"export_cancel_test: {len(checks)} checks passed")
tmp.cleanup()
