from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..path_sandbox import SafePathResolver
from ..protocol import BridgeError


def _bpy() -> Any:
    import bpy

    return bpy


def save_copy(args: dict[str, Any], context: Any) -> dict[str, Any]:
    bpy = _bpy()
    if not context.project_root:
        raise BridgeError("PROJECT_ROOT_NOT_CONFIGURED", "Project root is not configured.", status=409)
    resolver = SafePathResolver(context.project_root)
    target = resolver.resolve_new_file(args["relative_path"], create_directories=args.get("create_directories", False), suffix=".blend")
    # Reserve the name exclusively, as save_as does, so a concurrent writer is never overwritten
    # (audit R05). The check in resolve_new_file alone leaves a window before Blender writes.
    try:
        handle = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409) from exc
    except OSError as exc:
        raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
    os.close(handle)
    try:
        try:
            outcome = bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=bool(args.get("compress", True)),
                                                  copy=True, check_existing=False)
        except TypeError:
            current = bpy.data.filepath
            try:
                outcome = bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=bool(args.get("compress", True)),
                                                      check_existing=False)
            finally:
                if current:
                    bpy.data.filepath = current
        if "FINISHED" not in outcome or not target.is_file() or target.stat().st_size == 0:
            raise BridgeError("BLENDER_CONTEXT_ERROR", "Blender did not write the file copy.", status=500)
    except BaseException as exc:
        try:
            if target.is_file() and target.stat().st_size == 0:
                target.unlink()  # only the empty reservation we created, never foreign content
        except OSError:
            pass
        if isinstance(exc, BridgeError) or not isinstance(exc, Exception):
            raise
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Unable to save a Blender file copy.", status=500, details={"type": type(exc).__name__}) from exc
    stat = target.stat()
    root = Path(context.project_root).resolve()
    return {
        "relative_path": target.resolve().relative_to(root).as_posix(),
        "size": stat.st_size,
        "timestamp": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
    }
