"""File protocol shared with the isolated worker. No Blender imports."""
import json
import os
from pathlib import Path
import shutil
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


WORK = ".work-"
MARK = ".bridge-work"


def mark_work(directory):
    """Tag a scratch directory as created by the worker, so cleanup never guesses by name."""
    (Path(directory) / MARK).write_bytes(b"")


def clean_work(folder):
    """Remove the worker's scratch directories. Call only while no worker can be using them."""
    for path in folder.glob(WORK + "*"):
        if (path.is_dir() and not path.is_symlink() and not getattr(path, "is_junction", lambda: False)()
                and (path / MARK).is_file() and not (path / MARK).is_symlink()):
            shutil.rmtree(path, ignore_errors=True)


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
