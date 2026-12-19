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
from blender_chatgpt_bridge import file_reservation  # noqa: E402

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


def lock_released(lock, content=b""):
    """Our sidecar is never written or removed: a new one stays empty (audits #861, #865, #867)."""
    return lock.is_file() and lock.read_bytes() == content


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
        ok(lock_released(root / (name + ".bridge-lock")), f"{label} releases its reservation file")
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
ok(lock_released(lockfile), "orphaned lock file is taken over by the next owner")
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
# 5d''. A leftover that carries the marker of older builds is taken over without changing it.
marked = root / "marked.blend.bridge-lock"
marked.write_bytes(file_reservation._MARKER)
dispatch("save_copy", {"relative_path": "marked.blend"}, ctx)
ok((root / "marked.blend").is_file() and lock_released(marked, file_reservation._MARKER),
   "a dead Bridge writer's marked lock is taken over unchanged")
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
ok(not (root / "failing.blend").exists() and lock_released(root / "failing.blend.bridge-lock"),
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
ok((root / "twice.blend").is_file() and lock_released(root / "twice.blend.bridge-lock"), "one winner, lock released")

# 6. Nothing is ever written into, emptied or removed from a sidecar (audit #867 R05): every
#    os call of a save is watched, for a fresh sidecar and for each kind of leftover we reuse.
real_release = file_reservation._release
real_read_all = file_reservation._read_all
MARKER = file_reservation._MARKER


def op_args(op, name):
    args = {"relative_path": name}
    if op == "manage_file":
        args.update(action="save_as", operation_id=__import__("uuid").uuid4().hex,
                    expected_session_id=str(__import__("uuid").uuid4()))
    return args


def attempt(op, name):
    try:
        dispatch(op, op_args(op, name), ctx)
        return "OK"
    except BridgeError as error:
        return error.code


def watched(action):
    """Run action and return every os call that changed a sidecar."""
    lock_fds, changes, saved = set(), [], {}
    is_lock = lambda p: str(p).endswith(file_reservation._LOCK_SUFFIX)

    def wrap(name, make):
        saved[name] = getattr(os, name)
        setattr(os, name, make(saved[name]))

    def opener(real):
        def fake(path, flags, *a, **k):
            fd = real(path, flags, *a, **k)
            if is_lock(path):
                lock_fds.add(fd)
            return fd
        return fake

    def by_fd(name):
        def make(real):
            def fake(fd, *a, **k):
                if fd in lock_fds:
                    changes.append(name)
                return real(fd, *a, **k)
            return fake
        return make

    def by_path(name):
        def make(real):
            def fake(*paths, **k):
                if any(is_lock(p) for p in paths):
                    changes.append(name)
                return real(*paths, **k)
            return fake
        return make

    wrap("open", opener)
    for name in ("write", "ftruncate"):
        wrap(name, by_fd(name))
    for name in ("truncate", "remove", "unlink", "replace", "rename"):
        wrap(name, by_path(name))
    try:
        result = action()
    finally:
        for name, real in saved.items():
            setattr(os, name, real)
    return result, changes, lock_fds


def released(lock):
    probe = os.open(lock, os.O_RDWR | file_reservation._BINARY)
    try:
        return file_reservation._try_lock(probe)
    finally:
        file_reservation._release(probe)


for op in ("save_copy", "manage_file"):
    for label, leftover in (("fresh", None), ("empty", b""), ("prefix3", MARKER[:3]), ("marker", MARKER)):
        name = f"nowrite_{op}_{label}.blend"
        lock = root / (name + ".bridge-lock")
        if leftover is not None:
            lock.write_bytes(leftover)
        result, changes, fds = watched(lambda: attempt(op, name))
        tag = f"{op} {label}"
        ok(result == "OK" and (root / name).is_file(), f"{tag}: save succeeds (got {result})")
        ok(fds, f"{tag}: the sidecar was opened under watch")
        ok(changes == [], f"{tag}: no write, truncate or removal of the sidecar ({changes})")
        ok(lock.read_bytes() == (leftover or b""), f"{tag}: sidecar content unchanged")
        ok(released(lock), f"{tag}: our handle is released")

# 7. A foreign file swapped in at the lock path right after our release is never removed
#    (audit #861 R05, Windows deleted it by name).
for label, name in (("save_copy", "swap_copy.blend"), ("manage_file", "swap_as.blend")):
    lock = root / (name + ".bridge-lock")
    swapped = []

    def release_then_swap(fd, lock=lock, swapped=swapped):
        real_release(fd)
        if not swapped:
            side = root / "swap.foreign"
            side.write_bytes(b"FOREIGN-SWAP")
            os.replace(side, lock)
            swapped.append(True)

    file_reservation._release = release_then_swap
    try:
        result = attempt(label, name)
    finally:
        file_reservation._release = real_release
    ok(swapped and result == "OK" and (root / name).is_file(), f"{label}: save succeeds")
    ok(lock.is_file() and lock.read_bytes() == b"FOREIGN-SWAP", f"{label}: swapped-in foreign file survives")

# 8. A foreign writer appends to the sidecar during the save: every byte stays. On Windows the
#    operating-system lock covers byte 0, so a write into an empty held sidecar is refused by the
#    system instead (the foreign writer sees the error); it is never silently overwritten.
def foreign_append(lock, data):
    """Append like a program outside the lock protocol; return what actually landed."""
    try:
        with open(lock, "ab") as handle:
            handle.write(data)
        return data
    except PermissionError:
        if sys.platform != "win32":
            raise
        return b""


appended = []


def appending(**kw):
    appended.append(foreign_append(root / "append.blend.bridge-lock", b"X"))
    return real_save(**kw)


files._bpy = lambda: SimpleNamespace(data=real_bpy.data, ops=SimpleNamespace(wm=SimpleNamespace(save_as_mainfile=appending)))
try:
    dispatch("save_copy", {"relative_path": "append.blend"}, ctx)
finally:
    files._bpy = lambda: real_bpy
ok((root / "append.blend").is_file(), "save with a foreign append succeeds")
ok((root / "append.blend.bridge-lock").read_bytes() == appended[0], "a sidecar with foreign bytes appended keeps them")

# 9. A foreign writer outside the lock protocol appends at every step of the reservation
#    (audits #863, #865, #867 R05): right after we create the sidecar, right after we lock it,
#    right before we release it, and right after we read a reusable leftover. The save goes
#    through (the existence check before it still guards the target) and every foreign byte
#    survives, because the Bridge never writes into a sidecar.
real_try_lock = file_reservation._try_lock
real_same_file = file_reservation._same_file


def hook_once(real, before, lock, done):
    def fake(*a):
        if before and not done:
            done.append(foreign_append(lock, b"FOREIGN"))
        out = real(*a)
        if not before and not done:
            done.append(foreign_append(lock, b"FOREIGN"))
        return out
    return fake


STAGES = (
    ("after_create", "_try_lock", real_try_lock, True, None),
    ("after_lock", "_same_file", real_same_file, True, None),
    ("before_release", "_release", real_release, True, None),
    ("after_leftover_read", "_read_all", real_read_all, False, MARKER[:3]),
    ("after_marker_read", "_read_all", real_read_all, False, MARKER),
)
for op in ("save_copy", "manage_file"):
    for stage, attr, real, before, leftover in STAGES:
        name = f"foreign_{op}_{stage}.blend"
        lock = root / (name + ".bridge-lock")
        if leftover is not None:
            lock.write_bytes(leftover)
        done = []
        setattr(file_reservation, attr, hook_once(real, before, lock, done))
        try:
            result = attempt(op, name)
        finally:
            setattr(file_reservation, attr, real)
        tag = f"{op} {stage}"
        ok(len(done) == 1, f"{tag}: the foreign writer ran")
        ok(done[0] == b"FOREIGN" or (sys.platform == "win32" and not leftover),
           f"{tag}: a foreign write is only ever refused by the OS lock on an empty held sidecar")
        expected = (leftover or b"") + done[0]
        ok(result == "OK" and (root / name).is_file(), f"{tag}: save succeeds (got {result})")
        ok(lock.read_bytes() == expected, f"{tag}: all {len(expected)} bytes kept")
        ok(released(lock), f"{tag}: our handle is released")
        ok(attempt(op, name) == "TARGET_ALREADY_EXISTS" and lock.read_bytes() == expected,
           f"{tag}: a second save is refused and leaves the sidecar unchanged")

# 10. Leftovers of older Bridge builds (audit #866): every prefix of their marker, including
#     empty and complete, is reused unchanged; the same with foreign bytes appended is refused
#     unchanged and our handle is released.
for n in range(len(MARKER) + 1):
    for op in (("save_copy", "manage_file") if n in (0, 3, len(MARKER)) else ("save_copy",)):
        name = f"old_{op}_{n}.blend"
        lock = root / (name + ".bridge-lock")
        lock.write_bytes(MARKER[:n])
        ok(attempt(op, name) == "OK" and (root / name).is_file(), f"{op} prefix {n}: reused")
        ok(lock.read_bytes() == MARKER[:n] and released(lock), f"{op} prefix {n}: unchanged and released")
    name = f"oldforeign_{n}.blend"
    lock = root / (name + ".bridge-lock")
    lock.write_bytes(MARKER[:n] + b"FOREIGN")
    ok(attempt("save_copy", name) == "TARGET_ALREADY_EXISTS" and not (root / name).exists(),
       f"prefix {n} + foreign: refused")
    ok(lock.read_bytes() == MARKER[:n] + b"FOREIGN" and released(lock), f"prefix {n} + foreign: unchanged and released")

print(f"save_copy_race_test: {len(checks)} checks passed")
tmp.cleanup()
