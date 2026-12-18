"""save_copy reserves its target exclusively (audit R05)."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch  # noqa: E402
from blender_chatgpt_bridge.operations import files  # noqa: E402
from blender_chatgpt_bridge.path_sandbox import SafePathResolver  # noqa: E402
from blender_chatgpt_bridge.protocol import BridgeError  # noqa: E402

tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
ctx = BridgeContext(str(root), str(root))
checks = []


def ok(cond, label):
    if not cond:
        raise AssertionError(label)
    checks.append(label)


def expect(code, **kw):
    try:
        dispatch("save_copy", kw, ctx)
    except BridgeError as error:
        ok(error.code == code, f"{code} (got {error.code})")
        return
    raise AssertionError(f"accepted, expected {code}")


# 1. A writer takes the name between the pre-check and the save.
original = SafePathResolver.resolve_new_file


def racing(self, *a, **k):
    target = original(self, *a, **k)
    target.write_bytes(b"FOREIGN")
    return target


SafePathResolver.resolve_new_file = racing
try:
    expect("TARGET_ALREADY_EXISTS", relative_path="raced.blend")
finally:
    SafePathResolver.resolve_new_file = original
ok((root / "raced.blend").read_bytes() == b"FOREIGN", "foreign bytes of the racing writer are untouched")

# 2. The operator reports CANCELLED: no half-written or empty file stays behind.
real_bpy = files._bpy()
fake = SimpleNamespace(data=real_bpy.data, ops=SimpleNamespace(wm=SimpleNamespace(
    save_as_mainfile=lambda **kw: {"CANCELLED"})))
files._bpy = lambda: fake
try:
    expect("BLENDER_CONTEXT_ERROR", relative_path="cancelled.blend")
finally:
    files._bpy = lambda: real_bpy
ok(not (root / "cancelled.blend").exists(), "cancelled operator leaves no reservation behind")

# 3. Normal path and a second attempt on the same name.
files._bpy = lambda: real_bpy
result = dispatch("save_copy", {"relative_path": "ok.blend"}, ctx)
ok(result["size"] > 0 and (root / "ok.blend").is_file(), "regular copy is written")
first = (root / "ok.blend").read_bytes()
expect("TARGET_ALREADY_EXISTS", relative_path="ok.blend")
ok((root / "ok.blend").read_bytes() == first, "existing copy is never overwritten")

print(f"save_copy_race_test: {len(checks)} checks passed")
tmp.cleanup()
