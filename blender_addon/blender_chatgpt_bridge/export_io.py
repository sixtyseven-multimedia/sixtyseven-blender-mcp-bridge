"""File protocol shared with the isolated worker. No Blender imports."""
import json
import os
from pathlib import Path
import tempfile
import time


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as stream:
        json.dump(data, stream, allow_nan=False)
    try:
        for attempt in range(10):
            try:
                os.replace(stream.name, path)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(.02)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def read(path):
    if path.is_symlink() or path.stat().st_size > 8_000_000:
        raise ValueError("Invalid metadata")
    return json.loads(path.read_text(encoding="utf8"))


def frame_path(folder, job, index):
    first = job["frame_start"]
    digits = max(4, len(str(first + job["total"] - 1)))
    ext = "jpg" if job["format"] == "jpeg" else "png"
    return folder / f"{folder.name}_{first + index:0{digits}d}.{ext}"


def lock(path, *, create=True):
    if path.is_symlink():
        raise ValueError("Unsafe lock")
    try:
        handle = path.open("a+b" if create else "r+b")
    except FileNotFoundError:
        return None
    try:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError:
        handle.close()
        return None
