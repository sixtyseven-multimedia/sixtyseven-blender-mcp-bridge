from __future__ import annotations

import errno
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .protocol import BridgeError

_LOCK_SUFFIX = ".bridge-lock"
# Content of every lock file this add-on creates. A file at the lock path is only ever reused
# when its content proves that a Bridge writer created it (audit #852 R05); none is ever removed.
_MARKER = b"blender-chatgpt-bridge save lock v1\n"
_BINARY = getattr(os, "O_BINARY", 0)  # Windows: no newline translation of the marker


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


def _write_marker(fd: int) -> None:
    """Write the complete marker into a lock file we just created, or raise OSError (audit #861)."""
    os.lseek(fd, 0, os.SEEK_SET)
    view = memoryview(_MARKER)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise OSError(errno.EIO, "short write of the save lock marker")
        view = view[written:]
    if _read_all(fd) != _MARKER:
        raise OSError(errno.EIO, "save lock marker did not read back")


def _abandon_fresh(fd: int) -> None:
    """Release a lock file we created ourselves but could not mark, and change nothing in it.

    The file is never read, emptied or removed here: any content check before such a change
    leaves a window in which a foreign writer outside the lock protocol could append bytes that
    the change would then destroy (audit #865 R05). What stays behind is empty, a prefix of our
    marker or the complete marker, possibly followed by foreign bytes. _acquire reuses the first
    three on the next attempt without a Blender restart and refuses anything else untouched.
    """
    _release(fd)


def _acquire(lock: Path) -> int:
    """Return a locked handle on the sidecar. Its content is never changed once written."""
    for _ in range(8):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_RDWR | _BINARY)
        except FileExistsError:
            fd = -1
        except OSError as exc:
            raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
        if fd >= 0:
            # Freshly created by us. Lock before anything else, then mark it as ours.
            if not _try_lock(fd):
                os.close(fd)
                raise _busy()
            if not _same_file(fd, lock):
                _release(fd)
                continue
            try:
                _write_marker(fd)
            except BaseException as exc:
                _abandon_fresh(fd)
                if isinstance(exc, OSError):
                    raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
                raise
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
            # Our complete marker (a finished or crashed Bridge writer), empty (older Bridge
            # builds) or a marker write of ours that failed part way (audit #865 R05): take it
            # over as it is, without writing to it.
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

    The sidecar is never removed, emptied or rewritten once created, on any platform (audits
    #861 and #865 R05): every content check before such a change leaves a window in which a
    foreign writer outside the lock protocol could append or swap in bytes that the change would
    destroy. A later Bridge writer takes over a sidecar that holds our marker, a prefix of it or
    nothing; a sidecar with any other content is left untouched and the save is refused (audit
    #852 R05).
    """
    lock = target.with_name(target.name + _LOCK_SUFFIX)
    fd = _acquire(lock)
    try:
        if os.path.lexists(target):
            raise _busy()
        yield
    finally:
        _release(fd)
