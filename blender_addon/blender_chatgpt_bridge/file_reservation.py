from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .protocol import BridgeError

_LOCK_SUFFIX = ".bridge-lock"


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


def _same_file(fd: int, path: Path) -> bool:
    try:
        return os.path.samestat(os.fstat(fd), os.stat(path))
    except OSError:
        return False


def _acquire(lock: Path) -> int:
    for _ in range(8):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_RDWR)
        except OSError as exc:
            raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
        if not _try_lock(fd):
            os.close(fd)
            raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409)
        # A previous owner may have removed the file between our open and our lock.
        if _same_file(fd, lock):
            return fd
        _unlock(fd)
        os.close(fd)
    raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409)


@contextmanager
def reserved_target(target: Path) -> Iterator[None]:
    """Reserve a new .blend name exclusively while Blender writes it (audit R05).

    The reservation is an operating-system lock on a sidecar file, never an empty file at the
    target itself: with the default save_version Blender rotates an existing target into
    <target>1, which would overwrite a valid backup. The lock is held for the whole write and
    is released by the system when the owner exits, so a crashed writer never blocks the name
    and a living slow writer is never taken over. Nothing but our own lock file is ever removed.
    """
    lock = target.with_name(target.name + _LOCK_SUFFIX)
    fd = _acquire(lock)
    try:
        if os.path.lexists(target):
            raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409)
        yield
    finally:
        if sys.platform != "win32":
            try:
                lock.unlink()  # while still holding the lock, so nobody else owns this inode
            except OSError:
                pass
        _unlock(fd)
        os.close(fd)
        if sys.platform == "win32":
            try:
                lock.unlink()  # fails while another process already holds it: then it is theirs
            except OSError:
                pass
