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
# or removed when its content proves that a Bridge writer created it (audit #852 R05).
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


def _abandon_fresh(fd: int, lock: Path) -> None:
    """Undo a lock file we created ourselves but could not mark, and always release it.

    Only content that provably came from us (empty, or a prefix of our marker, i.e. a partial
    or complete write of ours) is emptied: an empty leftover never blocks the name (see
    _acquire), so a later attempt succeeds without a Blender restart even where the file cannot
    be removed. On POSIX it is then removed while still locked, so nobody else can own this
    inode. Anything else means a foreign writer touched the file outside the lock protocol; its
    bytes are kept untouched and only our handle is released (audit #863 R05).
    """
    try:
        try:
            content = _read_all(fd)
        except OSError:
            return  # cannot prove the content is ours: leave it as it is
        if not _MARKER.startswith(content):
            return  # foreign bytes: keep them
        try:
            os.ftruncate(fd, 0)
        except OSError:
            return
        if sys.platform != "win32":
            try:
                if _same_file(fd, lock):
                    lock.unlink()
            except OSError:
                pass
    finally:
        _release(fd)


def _acquire(lock: Path) -> tuple[int, bool]:
    """Return (fd, removable). removable is True only for a lock file that is provably ours."""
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
                _abandon_fresh(fd, lock)
                if isinstance(exc, OSError):
                    raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
                raise
            return fd, True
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
        if content == _MARKER:
            return fd, True  # left by a Bridge writer that died: take it over and clean it up
        if content == b"":
            return fd, False  # empty leftover (older Bridge builds): usable, but left in place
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
    and a living slow writer is never taken over. A sidecar is removed only when its content
    proves a Bridge writer created it; a file with unknown content is never changed or removed,
    and the save is refused instead (audit #852 R05).

    Removal is bound to the file we hold (audit #861 R05): on POSIX the sidecar is unlinked while
    still locked, only if it is the same inode and still carries exactly our marker. Windows can
    only delete by name after the handle is closed, which a foreign file swapped in at that moment
    would not survive, so there the marked sidecar is left in place; the next Bridge writer takes
    it over like the lock of a writer that died.
    """
    lock = target.with_name(target.name + _LOCK_SUFFIX)
    fd, removable = _acquire(lock)
    try:
        if os.path.lexists(target):
            raise _busy()
        yield
    finally:
        try:
            if removable and sys.platform != "win32":
                try:
                    if _same_file(fd, lock) and _read_all(fd) == _MARKER:
                        lock.unlink()  # while still holding the lock, so nobody else owns this inode
                except OSError:
                    pass
        finally:
            _release(fd)
