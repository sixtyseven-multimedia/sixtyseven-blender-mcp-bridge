from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .protocol import BridgeError

_LOCK_SUFFIX = ".bridge-lock"
# Content that Bridge builds up to e619902 wrote into their lock files. New sidecars stay empty
# (audit #867 R05); a leftover holding this marker, a prefix of it or nothing is still reused.
# Any other content is never reused, changed or removed (audit #852 R05).
_MARKER = b"blender-chatgpt-bridge save lock v1\n"
_BINARY = getattr(os, "O_BINARY", 0)  # Windows: no newline translation when reading leftovers


def _try_lock(fd: int) -> bool:
    """Take an exclusive, non-blocking operating-system lock that dies with the process."""
    try:
        if sys.platform == "win32":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(fd: int) -> None:
    try:
        if sys.platform == "win32":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass


def _release(fd: int) -> None:
    _unlock(fd)
    os.close(fd)


def _same_file(fd: int, path: Path) -> bool:
    try:
        return os.path.samestat(os.fstat(fd), os.stat(path))
    except OSError:
        return False


def _busy() -> BridgeError:
    return BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409)


def _read_all(fd: int) -> bytes:
    os.lseek(fd, 0, os.SEEK_SET)
    chunks = []
    while True:
        chunk = os.read(fd, 4096)
        if not chunk:
            return b"".join(chunks)
        chunks.append(chunk)
        if sum(len(c) for c in chunks) > len(_MARKER):
            return b"".join(chunks)  # longer than any lock of ours: unknown content


def _acquire(lock: Path) -> int:
    """Return a locked handle on the sidecar. Nothing is ever written into a sidecar."""
    for _ in range(8):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_RDWR | _BINARY)
        except FileExistsError:
            fd = -1
        except OSError as exc:
            raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
        if fd >= 0:
            # Freshly created by us. Lock it and leave it empty: nothing is ever written into a
            # sidecar, so a foreign writer outside the lock protocol can never have its bytes
            # overwritten by ours (audit #867 R05). The operating-system lock alone protects it.
            if not _try_lock(fd):
                os.close(fd)
                raise _busy()
            if not _same_file(fd, lock):
                _release(fd)
                continue
            return fd
        # Something already sits at the lock path. Never create, truncate or write it.
        try:
            fd = os.open(lock, os.O_RDWR | _BINARY)
        except FileNotFoundError:
            continue  # its owner just removed it: try to create our own again
        except OSError as exc:
            raise _busy() from exc
        if not _try_lock(fd):
            os.close(fd)
            raise _busy()  # a living writer owns it
        if not _same_file(fd, lock):
            _release(fd)
            continue
        try:
            content = _read_all(fd)
        except OSError:
            _release(fd)
            raise _busy()
        if _MARKER.startswith(content):
            # Empty (this and very old Bridge builds), the marker of builds up to e619902 or a
            # marker write of theirs that failed part way (audit #865 R05): take it over as it
            # is, without writing to it.
            return fd
        _release(fd)  # unknown content: not ours, keep it untouched and refuse
        raise BridgeError("TARGET_ALREADY_EXISTS", "Target is reserved by an unknown file.", status=409)
    raise _busy()


@contextmanager
def reserved_target(target: Path) -> Iterator[None]:
    """Reserve a new .blend name exclusively while Blender writes it (audit R05).

    The reservation is an operating-system lock on a sidecar file, never an empty file at the
    target itself: with the default save_version Blender rotates an existing target into
    <target>1, which would overwrite a valid backup. The lock is held for the whole write and
    is released by the system when the owner exits, so a crashed writer never blocks the name
    and a living slow writer is never taken over.

    The sidecar is created empty and never written, emptied or removed, on any platform (audits
    #861, #865 and #867 R05): every write or content check before a change leaves a window in
    which a foreign writer outside the lock protocol could add or swap in bytes that the change
    would destroy. A later Bridge writer takes over a sidecar that is empty or holds the marker
    of older builds or a prefix of it; a sidecar with any other content is left untouched and
    the save is refused (audit #852 R05).
    """
    lock = target.with_name(target.name + _LOCK_SUFFIX)
    fd = _acquire(lock)
    try:
        if os.path.lexists(target):
            raise _busy()
        yield
    finally:
        _release(fd)
