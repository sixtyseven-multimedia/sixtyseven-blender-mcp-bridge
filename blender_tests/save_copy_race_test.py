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

# 4. A valid backup next to a missing target must survive: Blender rotates an existing target
# into <name>.blend1, so the reservation must never create an empty file at the target.
prefs = bpy.context.preferences.filepaths
saved_versions = prefs.save_version
prefs.save_version = 1
try:
    for label, make in (
        ("save_copy", lambda name: dispatch("save_copy", {"relative_path": name}, ctx)),
        ("manage_file save_as", lambda name: dispatch(
            "manage_file", {"action": "save_as", "relative_path": name, "operation_id": "a" * 32,
                            "expected_session_id": str(__import__("uuid").uuid4())}, ctx)),
    ):
        name = label.replace(" ", "_") + ".blend"
        backup = root / (name + "1")
        bpy.ops.wm.save_as_mainfile(filepath=str(root / "seed.blend"), copy=True)
        (root / "seed.blend").rename(backup)
        content = backup.read_bytes()
        make(name)
        ok((root / name).is_file() and (root / name).stat().st_size > 0, f"{label} writes the target next to the backup")
        ok(backup.read_bytes() == content, f"{label} leaves a valid .blend1 backup untouched")
        ok(not list(root.glob("*.bridge-lock")), f"{label} removes its reservation file")
finally:
    prefs.save_version = saved_versions

print(f"save_copy_race_test: {len(checks)} checks passed")
tmp.cleanup()
