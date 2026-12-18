from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .protocol import BridgeError


# A lock left behind by a crashed Blender must not block the name for ever.
STALE_LOCK_SECONDS = 15 * 60


def _drop_stale(lock: Path) -> None:
    try:
        if time.time() - lock.stat().st_mtime > STALE_LOCK_SECONDS:
            lock.unlink()
    except OSError:
        pass


@contextmanager
def reserved_target(target: Path) -> Iterator[None]:
    """Reserve a new .blend name exclusively while Blender writes it (audit R05).

    The reservation is a separate sidecar lock file, never an empty file at the target
    itself: with the default save_version Blender rotates an existing target into
    <target>1, which would overwrite a valid backup with the empty reservation.
    """
    lock = target.with_name(target.name + ".bridge-lock")
    _drop_stale(lock)
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409) from exc
    except OSError as exc:
        raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
    os.close(handle)
    try:
        if os.path.lexists(target):
            raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409)
        yield
    finally:
        try:
            lock.unlink()
        except OSError:
            pass
