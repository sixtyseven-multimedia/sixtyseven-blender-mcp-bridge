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

# 5. Lock handling with real processes: the lock is an operating-system lock held by the
# writer, never taken over because of its age, and released when the owner dies.
import os, subprocess, time
from blender_chatgpt_bridge.file_reservation import reserved_target
CHILD = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from blender_chatgpt_bridge.file_reservation import reserved_target\n"
    "from blender_chatgpt_bridge.protocol import BridgeError\n"
    "t = Path(sys.argv[2])\n"
    "mode = sys.argv[3]\n"
    "try:\n"
    "    with reserved_target(t):\n"
    "        print('GOT', flush=True)\n"
    "        if mode == 'hold':\n"
    "            time.sleep(60)\n"
    "        if mode == 'die':\n"
    "            import os; os._exit(0)\n"
    "except BridgeError as e:\n"
    "    print('REFUSED', e.code, flush=True)\n"
)
addon = str(Path(__file__).resolve().parents[1] / "blender_addon")
py = [sys.executable if "python" in Path(sys.executable).name.lower() else "python"]


def child(name, mode):
    return subprocess.Popen(py + ["-c", CHILD, addon, str(root / name), mode], stdout=subprocess.PIPE, text=True)


# 5a. A living owner in another process: refused, even after its lock file looks ancient.
holder = child("held.blend", "hold")
ok(holder.stdout.readline().strip() == "GOT", "child process owns the reservation")
lockfile = root / "held.blend.bridge-lock"
old = time.time() - 7200
os.utime(lockfile, (old, old))
expect("TARGET_ALREADY_EXISTS", relative_path="held.blend")
ok(lockfile.exists(), "a lock of a living owner is never taken over or removed, however old")
other = child("held.blend", "once")
ok(other.stdout.readline().strip() == "REFUSED TARGET_ALREADY_EXISTS", "third party is refused as well")
other.wait()
holder.kill(); holder.wait()
# 5b. The owner died (killed): the operating system released the lock, the name is usable.
dispatch("save_copy", {"relative_path": "held.blend"}, ctx)
ok((root / "held.blend").is_file(), "name is usable after the owner process was killed")
ok(not lockfile.exists(), "orphaned lock file is cleaned up by the next owner")
# 5c. Owner exits without cleanup (hard exit): same.
dead = child("dead.blend", "die"); dead.wait()
dispatch("save_copy", {"relative_path": "dead.blend"}, ctx)
ok((root / "dead.blend").is_file(), "name is usable after a hard exit of the owner")
# 5d. A file at the lock path whose content does not prove a Bridge origin is never changed or
#     removed, and the save is refused instead (audit #852 R05) - on success and on failure paths.
import hashlib
foreign = root / "keep.blend.bridge-lock"
foreign.write_bytes(b"not ours")
digest = hashlib.sha256(foreign.read_bytes()).hexdigest()
expect("TARGET_ALREADY_EXISTS", relative_path="keep.blend")
ok(foreign.is_file() and hashlib.sha256(foreign.read_bytes()).hexdigest() == digest,
   "a foreign sidecar keeps its existence and content")
ok(not (root / "keep.blend").exists(), "no target is written next to a foreign sidecar")
age0 = root / "fresh.blend.bridge-lock"
age0.write_bytes(b"x")
expect("TARGET_ALREADY_EXISTS", relative_path="fresh.blend")
ok(age0.read_bytes() == b"x", "a brand-new foreign sidecar is kept as well")
# 5d'. An empty leftover (older Bridge builds) does not block and is left in place.
empty = root / "empty.blend.bridge-lock"
empty.write_bytes(b"")
dispatch("save_copy", {"relative_path": "empty.blend"}, ctx)
ok((root / "empty.blend").is_file() and empty.is_file(), "an empty leftover does not block and is not removed")
# 5d''. A leftover that carries our marker (a crashed Bridge writer) is taken over and cleaned up.
from blender_chatgpt_bridge import file_reservation  # noqa: E402
marked = root / "marked.blend.bridge-lock"
marked.write_bytes(file_reservation._MARKER)
dispatch("save_copy", {"relative_path": "marked.blend"}, ctx)
ok((root / "marked.blend").is_file() and not marked.exists(), "a dead Bridge writer's marked lock is cleaned up")
# 5e. Our own lock is released on failure.
class Boom(Exception):
    pass

def explode(**kw):
    raise Boom("disk full")

files._bpy = lambda: SimpleNamespace(data=real_bpy.data, ops=SimpleNamespace(wm=SimpleNamespace(save_as_mainfile=explode)))
try:
    expect("BLENDER_CONTEXT_ERROR", relative_path="failing.blend")
finally:
    files._bpy = lambda: real_bpy
ok(not (root / "failing.blend").exists() and not (root / "failing.blend.bridge-lock").exists(),
   "failed save leaves neither target nor lock")
dispatch("save_copy", {"relative_path": "failing.blend"}, ctx)
ok((root / "failing.blend").is_file(), "name is usable again after a failed save")

# Blender operators must run on the main thread, so the second writer is started from inside
# the first one's save: it sees the lock and must be refused without touching the file.
inner = []
real_save = real_bpy.ops.wm.save_as_mainfile
def nested(**kw):
    try:
        dispatch("save_copy", {"relative_path": "twice.blend"}, ctx)
        inner.append("ok")
    except BridgeError as error:
        inner.append(error.code)
    return real_save(**kw)
files._bpy = lambda: SimpleNamespace(data=real_bpy.data, ops=SimpleNamespace(wm=SimpleNamespace(save_as_mainfile=nested)))
try:
    dispatch("save_copy", {"relative_path": "twice.blend"}, ctx)
finally:
    files._bpy = lambda: real_bpy
ok(inner == ["TARGET_ALREADY_EXISTS"], f"concurrent writer during a save is refused ({inner})")
ok((root / "twice.blend").is_file() and not (root / "twice.blend.bridge-lock").exists(), "one winner, no lock left")

print(f"save_copy_race_test: {len(checks)} checks passed")
tmp.cleanup()
