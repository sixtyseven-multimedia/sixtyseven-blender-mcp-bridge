"""Document lifecycle: list, open, create and save .blend files; manage scenes; purge orphans.

Every document switch (new/open, also from the Blender UI) starts a new bridge
session: checkpoints and the operation register of the old document are
dropped, and stale mutating requests are refused instead of acting on the new
file. Files are always opened with scripts disabled.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..path_sandbox import BlendPathResolver
from ..protocol import BridgeError

# Mutating operations that do not change the loaded document's data.
NON_DOCUMENT_OPS = {"save_copy", "start_export", "cancel_export", "manage_file", "purge_orphans"}
NAME = re.compile(r"[^\x00-\x1f\x7f]{1,63}")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
LIST_SCAN_LIMIT = 5000
LIST_DEPTH = 6
MAX_SCENES_IN_STATUS = 64
PURGE_NAME_LIMIT = 100
PURGE_LIMIT = 100_000
DRIVER_SCAN_LIMIT = 50_000

STATE: dict[str, Any] = {"baseline": None, "modified": False, "carry": None, "switching": False}


def _bpy() -> Any:
    import bpy

    return bpy


def _iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------------------- state


def same_file(first: str | os.PathLike[str] | None, second: str | os.PathLike[str] | None) -> bool:
    """Compare paths robustly (8.3 short names, case, separators)."""
    if not first or not second:
        return False
    try:
        return os.path.samefile(first, second)
    except OSError:
        return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))


def _stat(path: str) -> tuple[int, int] | None:
    try:
        info = os.stat(path)
    except OSError:
        return None
    return info.st_size, info.st_mtime_ns


def capture_baseline() -> None:
    """Remember the on-disk state of the active file (bridge start, load, save)."""
    path = _bpy().data.filepath
    STATE["baseline"] = (path, _stat(path)) if path else None


def mark_modified(operation: str) -> None:
    if operation not in NON_DOCUMENT_OPS:
        STATE["modified"] = True


def has_unsaved_changes() -> bool:
    return bool(getattr(_bpy().data, "is_dirty", False)) or bool(STATE["modified"])


def external_change() -> str | None:
    """'modified', 'missing' or None for the active file compared with the remembered baseline."""
    path = _bpy().data.filepath
    baseline = STATE["baseline"]
    if not path or baseline is None or baseline[0] != path:
        return None
    current = _stat(path)
    if current is None:
        return "missing"
    if baseline[1] is not None and current != baseline[1]:
        return "modified"
    return None


def _controller() -> Any:
    from .. import bridge_server

    return bridge_server._controller


def on_load_post(*_args: Any) -> None:
    STATE["modified"] = False
    capture_baseline()
    controller = _controller()
    if controller is not None and controller.status in {"starting", "running"}:
        previous, current = controller.queue.rotate_session(STATE.get("carry"))
        STATE["rotation"] = (previous, current)


def on_save_post(*args: Any) -> None:
    saved = args[0] if args and isinstance(args[0], str) else None
    active = _bpy().data.filepath
    if saved is None or not same_file(saved, active):
        return  # A copy (save_copy, export snapshot) leaves the active document unchanged.
    STATE["modified"] = False
    capture_baseline()


def install_handlers() -> None:
    bpy = _bpy()
    from bpy.app.handlers import persistent

    for name, function in (("load_post", on_load_post), ("save_post", on_save_post)):
        handlers = getattr(bpy.app.handlers, name)
        for existing in [h for h in handlers if getattr(h, "__name__", "") == function.__name__
                         and getattr(h, "__module__", "") == function.__module__]:
            handlers.remove(existing)
        handlers.append(persistent(function))
    capture_baseline()
    STATE["modified"] = False


def remove_handlers() -> None:
    bpy = _bpy()
    for name, function in (("load_post", on_load_post), ("save_post", on_save_post)):
        handlers = getattr(bpy.app.handlers, name)
        for existing in [h for h in handlers if getattr(h, "__name__", "") == function.__name__
                         and getattr(h, "__module__", "") == function.__module__]:
            handlers.remove(existing)


# --------------------------------------------------------------------------- validation


def _fail(message: str) -> None:
    raise BridgeError("VALIDATION_ERROR", message, status=400)


def _keys(args: dict[str, Any], allowed: set[str]) -> None:
    extra = set(args) - allowed
    if extra:
        _fail(f"Unknown fields: {', '.join(sorted(extra))}.")


def _bool(args: dict[str, Any], key: str, default: bool = False) -> bool:
    value = args.get(key, default)
    if type(value) is not bool:
        _fail(f"{key} must be a boolean.")
    return value


def _int(args: dict[str, Any], key: str, lo: int, hi: int, default: int) -> int:
    value = args.get(key, default)
    if type(value) is not int or not lo <= value <= hi:
        _fail(f"{key} must be an integer from {lo} to {hi}.")
    return value


def _str(args: dict[str, Any], key: str, pattern: re.Pattern[str], required: bool = False) -> str | None:
    value = args.get(key)
    if value is None:
        if required:
            _fail(f"{key} is required.")
        return None
    if not isinstance(value, str) or not pattern.fullmatch(value):
        _fail(f"{key} is invalid.")
    return value


def _choice(args: dict[str, Any], key: str, options: tuple[str, ...], default: str | None = None) -> str:
    value = args.get(key, default)
    if value not in options:
        _fail(f"{key} must be one of: {', '.join(options)}.")
    return value


def _binding(args: dict[str, Any], required: bool) -> dict[str, str]:
    op = _str(args, "operation_id", ID)
    session = _str(args, "expected_session_id", UUID)
    if (op is None) != (session is None) or (required and op is None):
        _fail("operation_id and expected_session_id are required together.")
    return {"operation_id": op, "expected_session_id": session} if op else {}


PATH = re.compile(r".{1,512}", re.S)

FILE_FIELDS = {
    "new": {"discard_unsaved"},
    "open": {"relative_path", "discard_unsaved"},
    "save": {"overwrite_external_changes"},
    "save_as": {"relative_path", "create_directories", "compress"},
}
SCENE_FIELDS = {"create": {"name", "mode", "activate"}, "switch": {"name"}, "delete": {"name", "confirm"}}


def validate(operation: str, args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        _fail("Arguments must be an object.")
    if operation == "list_files":
        _keys(args, {"subfolder", "sort", "offset", "limit", "include_backups"})
        sub = args.get("subfolder")
        if sub is not None and (not isinstance(sub, str) or not PATH.fullmatch(sub)):
            _fail("subfolder is invalid.")
        return {"subfolder": sub, "sort": _choice(args, "sort", ("name", "modified"), "name"),
                "offset": _int(args, "offset", 0, LIST_SCAN_LIMIT, 0), "limit": _int(args, "limit", 1, 200, 50),
                "include_backups": _bool(args, "include_backups")}
    if operation == "manage_file":
        action = _choice(args, "action", tuple(FILE_FIELDS))
        _keys(args, {"action", "operation_id", "expected_session_id"} | FILE_FIELDS[action])
        result: dict[str, Any] = {"action": action, **_binding(args, True)}
        if "relative_path" in FILE_FIELDS[action]:
            result["relative_path"] = _str(args, "relative_path", PATH, required=True)
        for key in ("discard_unsaved", "overwrite_external_changes", "create_directories"):
            if key in FILE_FIELDS[action]:
                result[key] = _bool(args, key)
        if action == "save_as":
            result["compress"] = _bool(args, "compress", True)
        return result
    if operation == "manage_scenes":
        action = _choice(args, "action", tuple(SCENE_FIELDS))
        _keys(args, {"action", "operation_id", "expected_session_id"} | SCENE_FIELDS[action])
        result = {"action": action, "name": _str(args, "name", NAME, required=True), **_binding(args, True)}
        if action == "create":
            result["mode"] = _choice(args, "mode", ("empty", "link_copy", "full_copy"), "empty")
            result["activate"] = _bool(args, "activate")
        if action == "delete":
            result["confirm"] = _bool(args, "confirm")
        return result
    if operation == "purge_orphans":
        action = _choice(args, "action", ("preview", "apply"))
        _keys(args, {"action", "recursive", "purge_token", "operation_id", "expected_session_id"})
        result = {"action": action, "recursive": _bool(args, "recursive", True), **_binding(args, action == "apply")}
        token = _str(args, "purge_token", re.compile(r"[0-9a-f]{64}"), required=action == "apply")
        if action == "preview" and token is not None:
            _fail("purge_token is only accepted by apply.")
        if token:
            result["purge_token"] = token
        return result
    raise BridgeError("UNSUPPORTED_OPERATION", "Operation is not supported.", status=400)


# --------------------------------------------------------------------------- helpers


def _resolver(context: Any) -> BlendPathResolver:
    if not context.project_root:
        raise BridgeError("PROJECT_ROOT_NOT_CONFIGURED", "Project root is not configured.", status=409)
    return BlendPathResolver(context.project_root)


def _windows() -> list[Any]:
    wm = _bpy().context.window_manager
    return list(wm.windows) if wm is not None else []


def _active_scene() -> Any:
    bpy = _bpy()
    windows = _windows()
    return windows[0].scene if windows else bpy.context.scene


def document_state(context: Any) -> dict[str, Any]:
    bpy = _bpy()
    path = bpy.data.filepath
    relative = None
    if path and context.project_root:
        relative = BlendPathResolver(context.project_root).relative(path)
    controller = _controller()
    state = {
        "relative_path": relative,
        "untitled": not path,
        "outside_project_root": bool(path) and relative is None,
        "active_scene": _active_scene().name,
        "scene_count": len(bpy.data.scenes),
        "has_unsaved_changes": has_unsaved_changes(),
        "external_change": external_change(),
        "session_id": controller.queue.session_id if controller is not None else None,
    }
    info = _stat(path) if path else None
    if info is not None:
        state["file_bytes"] = info[0]
        state["file_modified"] = _iso(info[1] / 1e9)
    return state


def scene_listing() -> dict[str, Any]:
    bpy = _bpy()
    names = sorted(scene.name for scene in bpy.data.scenes)
    return {"scenes": names[:MAX_SCENES_IN_STATUS], "scene_count": len(names),
            "scenes_truncated": len(names) > MAX_SCENES_IN_STATUS}


def _require_clean(args: dict[str, Any]) -> None:
    if has_unsaved_changes() and not args.get("discard_unsaved"):
        raise BridgeError("UNSAVED_CHANGES", "The open file has unsaved changes. Save it first or pass discard_unsaved.",
                          status=409, details={"has_unsaved_changes": True})


def _python_report() -> dict[str, Any]:
    """Count drivers that need Python (blocked while scripts are disabled) and registered text scripts."""
    bpy = _bpy()
    scripted = 0
    seen = 0
    examples: list[str] = []
    groups = ("objects", "meshes", "materials", "node_groups", "shape_keys", "scenes", "worlds", "cameras",
              "lights", "curves", "armatures", "textures", "particles", "grease_pencils", "volumes", "lattices")
    for group in groups:
        for datablock in getattr(bpy.data, group, ()):
            data = getattr(datablock, "animation_data", None)
            trees = [getattr(datablock, "node_tree", None)]
            for owner in (data, *(getattr(t, "animation_data", None) for t in trees if t is not None)):
                if owner is None:
                    continue
                for curve in owner.drivers:
                    seen += 1
                    if seen > DRIVER_SCAN_LIMIT:
                        return {"python_drivers": scripted, "python_drivers_scan_truncated": True,
                                "python_driver_examples": examples, "registered_scripts": _text_scripts()}
                    driver = curve.driver
                    if driver.type == "SCRIPTED" and not getattr(driver, "is_simple_expression", False):
                        scripted += 1
                        if len(examples) < 5:
                            examples.append(f"{datablock.name}:{curve.data_path}"[:120])
    return {"python_drivers": scripted, "python_driver_examples": examples, "registered_scripts": _text_scripts()}


def _text_scripts() -> int:
    return sum(1 for text in _bpy().data.texts if getattr(text, "use_module", False))


# --------------------------------------------------------------------------- list_files


def list_files(args: dict[str, Any], context: Any) -> dict[str, Any]:
    resolver = _resolver(context)
    start = resolver.directory(args.get("subfolder"))
    active = _bpy().data.filepath
    suffixes = (".blend", ".blend1") if args["include_backups"] else (".blend",)
    found: list[dict[str, Any]] = []
    scanned = 0
    skipped_names = 0
    skipped_links = 0
    scan_truncated = False
    pending: list[tuple[Path, int]] = [(start, 0)]
    while pending and not scan_truncated:
        folder, depth = pending.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            scanned += 1
            if scanned > LIST_SCAN_LIMIT:
                scan_truncated = True
                break
            if entry.name.startswith("."):
                continue
            path = Path(entry.path)
            from ..path_sandbox import _is_link
            if _is_link(path):
                skipped_links += 1
                continue
            if entry.is_dir(follow_symlinks=False):
                if depth + 1 < LIST_DEPTH and BlendPathResolver.valid_name(entry.name):
                    pending.append((path, depth + 1))
                continue
            if not entry.name.lower().endswith(suffixes) or not entry.is_file(follow_symlinks=False):
                continue
            if not BlendPathResolver.valid_name(entry.name):
                skipped_names += 1
                continue
            info = entry.stat(follow_symlinks=False)
            relative = path.relative_to(resolver.root).as_posix()
            found.append({"relative_path": relative, "file_bytes": info.st_size, "modified": _iso(info.st_mtime),
                          "_mtime": info.st_mtime_ns,
                          "is_active": same_file(entry.path, active)})
    if args["sort"] == "modified":
        found.sort(key=lambda row: (-row["_mtime"], row["relative_path"].lower()))
    else:
        found.sort(key=lambda row: row["relative_path"].lower())
    offset, limit = args["offset"], args["limit"]
    page = [{k: v for k, v in row.items() if k != "_mtime"} for row in found[offset:offset + limit]]
    more = offset + limit < len(found)
    return {
        "files": page,
        "total": len(found),
        "offset": offset,
        "next_offset": offset + limit if more else None,
        "truncated": more or scan_truncated,
        "scan_truncated": scan_truncated,
        "skipped_unsupported_names": skipped_names,
        "skipped_links": skipped_links,
        "max_depth": LIST_DEPTH,
    }


# --------------------------------------------------------------------------- manage_file


def manage_file(args: dict[str, Any], context: Any) -> dict[str, Any]:
    handler = {"new": _new, "open": _open, "save": _save, "save_as": _save_as}[args["action"]]
    return handler(args, context)


def _switch(load: Any, context: Any) -> dict[str, Any]:
    """Run a document load; succeed only when Blender confirmed the load and the session rotated."""
    controller = _controller()
    queue = controller.queue if controller is not None else None
    before = queue.session_id if queue is not None else None
    STATE["carry"] = getattr(queue, "current_job", None)
    STATE.pop("rotation", None)
    try:
        try:
            outcome = load()
        except RuntimeError as exc:
            message = str(exc).split("failed:", 1)[-1].strip()[:240]
            raise BridgeError("FILE_UNREADABLE", "Blender could not load the file; the open document is unchanged.",
                              status=409, details={"blender_message": message, "session_id": before}) from exc
        if "FINISHED" not in outcome:
            raise BridgeError("FILE_UNREADABLE", "Blender did not load the file; the open document is unchanged.",
                              status=409, details={"session_id": before})
        rotation = STATE.get("rotation")
        if queue is not None and (rotation is None or rotation[0] != before):
            # load_post did not run: never report a switch Blender has not confirmed.
            raise BridgeError("BLENDER_CONTEXT_ERROR", "Document load could not be confirmed.", status=500)
    finally:
        STATE["carry"] = None
    return {"previous_session_id": before, "session_changed": True}


def _new(args: dict[str, Any], context: Any) -> dict[str, Any]:
    _require_clean(args)
    bpy = _bpy()
    switched = _switch(lambda: bpy.ops.wm.read_homefile(use_empty=True, load_ui=False), context)
    return {"action": "new", "changed": True, **switched, **document_state(context)}


def _open(args: dict[str, Any], context: Any) -> dict[str, Any]:
    resolver = _resolver(context)
    target = resolver.existing_blend(args["relative_path"])
    bpy = _bpy()
    active = bpy.data.filepath
    if same_file(active, target) \
            and not has_unsaved_changes() and external_change() is None:
        # Retried or redundant open: nothing to do, no new session.
        return {"action": "open", "changed": False, "session_changed": False, "scripts_disabled": True,
                **document_state(context), **_python_report()}
    _require_clean(args)
    switched = _switch(lambda: bpy.ops.wm.open_mainfile(filepath=str(target), load_ui=False, use_scripts=False), context)
    if not same_file(bpy.data.filepath, target):
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Blender loaded a different file than requested.", status=500)
    report = _python_report()
    warnings = []
    if report["python_drivers"] or report["registered_scripts"]:
        warnings.append("PYTHON_DISABLED: drivers or scripts in this file need Python and will not run.")
    return {"action": "open", "changed": True, "scripts_disabled": True, **switched, **document_state(context),
            **report, "warnings": warnings}


def _save(args: dict[str, Any], context: Any) -> dict[str, Any]:
    resolver = _resolver(context)
    bpy = _bpy()
    path = bpy.data.filepath
    if not path:
        raise BridgeError("NO_ACTIVE_FILE", "The document has never been saved; use save_as.", status=409)
    if resolver.relative(path) is None:
        raise BridgeError("PATH_OUTSIDE_PROJECT_ROOT", "The active file is outside the project root.", status=400)
    resolver.parts(resolver.relative(path))
    change = external_change()
    if change and not args.get("overwrite_external_changes"):
        raise BridgeError("FILE_CHANGED_EXTERNALLY", "The file on disk changed since it was opened or saved.",
                          status=409, details={"change": change})
    _write(lambda: bpy.ops.wm.save_mainfile(filepath=path, check_existing=False))
    if external_change() is not None:
        capture_baseline()
    STATE["modified"] = False
    return {"action": "save", "changed": True, "session_changed": False, **document_state(context)}


def _save_as(args: dict[str, Any], context: Any) -> dict[str, Any]:
    resolver = _resolver(context)
    target = resolver.new_blend(args["relative_path"], args.get("create_directories", False))
    bpy = _bpy()
    # Reserve the name exclusively so a concurrent writer cannot be overwritten.
    try:
        handle = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise BridgeError("TARGET_ALREADY_EXISTS", "Target file already exists.", status=409) from exc
    except OSError as exc:
        raise BridgeError("FILE_UNREADABLE", "Target cannot be created.", status=409) from exc
    os.close(handle)
    try:
        _write(lambda: bpy.ops.wm.save_as_mainfile(filepath=str(target), check_existing=False,
                                                   compress=args["compress"], relative_remap=True))
    except BaseException:
        try:
            if target.is_file() and target.stat().st_size == 0:
                target.unlink()
        except OSError:
            pass
        raise
    if not same_file(bpy.data.filepath, target):
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Save As did not switch the active file.", status=500)
    capture_baseline()
    STATE["modified"] = False
    return {"action": "save_as", "changed": True, "session_changed": False, **document_state(context)}


def _write(save: Any) -> None:
    try:
        outcome = save()
    except RuntimeError as exc:
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Blender could not write the file.", status=500,
                          details={"blender_message": str(exc)[:240]}) from exc
    if "FINISHED" not in outcome:
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Blender did not write the file.", status=500)


# --------------------------------------------------------------------------- scenes


def _scene(name: str) -> Any:
    scene = _bpy().data.scenes.get(name)
    if scene is None or scene.library is not None:
        raise BridgeError("SCENE_NOT_FOUND", "Scene not found.", status=409, details={"name": name})
    return scene


def _scene_users(target: Any) -> list[str]:
    bpy = _bpy()
    users = []
    for scene in bpy.data.scenes:
        if scene is target:
            continue
        if scene.background_set is target:
            users.append(f"background_set:{scene.name}")
        editor = scene.sequence_editor
        strips = getattr(editor, "strips_all", None) or getattr(editor, "sequences_all", ()) if editor else ()
        for strip in strips:
            if getattr(strip, "scene", None) is target:
                users.append(f"strip:{scene.name}/{strip.name}")
        tree = getattr(scene, "compositing_node_group", None) or getattr(scene, "node_tree", None)
        for node in getattr(tree, "nodes", ()):
            if getattr(node, "scene", None) is target:
                users.append(f"compositor:{scene.name}/{node.name}")
    for tree in bpy.data.node_groups:
        for node in tree.nodes:
            if getattr(node, "scene", None) is target:
                users.append(f"node_group:{tree.name}/{node.name}")
    return users[:16]


def _exclusive_objects(target: Any) -> int:
    others = {o for scene in _bpy().data.scenes if scene is not target for o in scene.objects}
    return sum(1 for o in target.objects if o not in others and not o.use_fake_user)


def manage_scenes(args: dict[str, Any], context: Any) -> dict[str, Any]:
    bpy = _bpy()
    action, name = args["action"], args["name"]
    windows = _windows()
    if action == "create":
        if bpy.data.scenes.get(name) is not None:
            raise BridgeError("TARGET_ALREADY_EXISTS", "A scene with this name exists.", status=409)
        source = _active_scene()
        if args["mode"] == "empty":
            scene = bpy.data.scenes.new(name)
        else:
            if not windows:
                raise BridgeError("BLENDER_CONTEXT_ERROR", "Copying a scene needs a Blender window.", status=409)
            before = set(bpy.data.scenes)
            with bpy.context.temp_override(window=windows[0], scene=source):
                outcome = bpy.ops.scene.new(type=args["mode"].upper())
            created = [s for s in bpy.data.scenes if s not in before]
            if "FINISHED" not in outcome or len(created) != 1:
                raise BridgeError("BLENDER_CONTEXT_ERROR", "Scene copy failed.", status=500)
            scene = created[0]
            scene.name = name
            for window in windows:  # scene.new activates the copy; keep the previous scene unless asked.
                if window.scene is scene:
                    window.scene = source
        if scene.name != name:
            bpy.data.scenes.remove(scene)
            raise BridgeError("VALIDATION_ERROR", "Scene name was not accepted by Blender.", status=400)
        if args["activate"]:
            _activate(scene, windows)
        STATE["modified"] = True
        return {"action": "create", "name": scene.name, "mode": args["mode"], **scene_listing(),
                "active_scene": _active_scene().name}
    scene = _scene(name)
    if action == "switch":
        _activate(scene, windows)
        STATE["modified"] = True
        return {"action": "switch", "name": scene.name, "active_scene": _active_scene().name, **scene_listing()}
    # delete
    if len(bpy.data.scenes) <= 1:
        raise BridgeError("SCENE_PROTECTED", "The last scene cannot be deleted.", status=409)
    if any(window.scene is scene for window in windows) or (not windows and bpy.context.scene is scene):
        raise BridgeError("SCENE_PROTECTED", "The active scene cannot be deleted; switch first.", status=409)
    users = _scene_users(scene)
    if users:
        raise BridgeError("SCENE_IN_USE", "Another scene or node uses this scene.", status=409, details={"users": users})
    exclusive = _exclusive_objects(scene)
    if not args.get("confirm"):
        raise BridgeError("CONFIRMATION_REQUIRED", "Deleting a scene is destructive; repeat with confirm.", status=409,
                          details={"name": scene.name, "objects": len(scene.objects), "objects_only_in_scene": exclusive})
    bpy.data.scenes.remove(scene, do_unlink=True)
    STATE["modified"] = True
    return {"action": "delete", "name": name, "objects_only_in_scene": exclusive,
            "active_scene": _active_scene().name, **scene_listing()}


def _activate(scene: Any, windows: list[Any]) -> None:
    if not windows:
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Switching scenes needs a Blender window.", status=409)
    for window in windows:
        window.scene = scene


# --------------------------------------------------------------------------- purge


SKIP_PURGE = {"scenes", "window_managers", "workspaces", "screens", "libraries"}


def _collections() -> list[tuple[str, Any]]:
    bpy = _bpy()
    names = []
    for attr in dir(bpy.data):
        if attr.startswith("_") or attr in SKIP_PURGE:
            continue
        value = getattr(bpy.data, attr, None)
        if hasattr(value, "rna_type") and getattr(value.rna_type, "identifier", "").startswith("BlendData") \
                and hasattr(value, "remove") and hasattr(value, "__iter__"):
            names.append((attr, value))
    return names


def _orphans(recursive: bool) -> list[Any]:
    bpy = _bpy()
    candidates = [(attr, ident) for attr, collection in _collections() for ident in collection
                  if not ident.use_fake_user and not getattr(ident, "is_embedded_data", False)]
    if len(candidates) > PURGE_LIMIT:
        raise BridgeError("BUDGET_EXCEEDED", "Too many data-blocks to analyse.", status=429)
    doomed = {ident for _attr, ident in candidates if ident.users == 0}
    if recursive and doomed:
        user_map = bpy.data.user_map(subset=[ident for _a, ident in candidates])
        changed = True
        while changed:
            changed = False
            for _attr, ident in candidates:
                if ident in doomed:
                    continue
                users = user_map.get(ident, set())
                # Only IDs whose every counted user is already doomed become orphans.
                if users and ident.users <= len(users) and all(user in doomed for user in users):
                    doomed.add(ident)
                    changed = True
    return sorted(doomed, key=lambda ident: (type(ident).__name__, ident.name_full))


def _purge_token(context: Any, doomed: list[Any]) -> str:
    controller = _controller()
    session = controller.queue.session_id if controller is not None else ""
    payload = json.dumps([session, _bpy().data.filepath,
                          [[type(ident).__name__, ident.name_full, ident.session_uid] for ident in doomed]])
    return hashlib.sha256(payload.encode()).hexdigest()


def _summary(doomed: list[Any]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for ident in doomed:
        counts[type(ident).__name__] = counts.get(type(ident).__name__, 0) + 1
    names = [f"{type(ident).__name__}:{ident.name_full}" for ident in doomed[:PURGE_NAME_LIMIT]]
    return {"total": len(doomed), "counts": counts, "names": names, "names_truncated": len(doomed) > PURGE_NAME_LIMIT}


def purge_orphans(args: dict[str, Any], context: Any) -> dict[str, Any]:
    doomed = _orphans(args["recursive"])
    token = _purge_token(context, doomed)
    if args["action"] == "preview":
        return {"action": "preview", "recursive": args["recursive"], "purge_token": token, **_summary(doomed),
                "fake_user_data_kept": True}
    if args["purge_token"] != token:
        raise BridgeError("PURGE_SET_CHANGED", "Orphan data changed since the preview; preview again.", status=409,
                          details=_summary(doomed))
    if not doomed:
        return {"action": "apply", "removed": 0, "counts": {}}
    summary = _summary(doomed)
    _bpy().data.batch_remove(ids=doomed)
    STATE["modified"] = True
    return {"action": "apply", "removed": summary["total"], "counts": summary["counts"]}
