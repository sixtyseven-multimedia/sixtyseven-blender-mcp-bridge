"""Inspect project .blend files and append objects, collections or scene contents.

Sources are resolved inside the project root and never opened, saved or changed
in the running Blender. Details and every append preflight come from an
isolated background worker that opens the source with scripts disabled. The
preflight checks resource budgets before anything is loaded. A failed append
removes every new data-block and verifies the inventory before reporting.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any

from ..path_sandbox import BlendPathResolver
from ..protocol import BridgeError
from . import documents

NAME = re.compile(r"[^\x00-\x1f\x7f]{1,63}")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PATH = re.compile(r".{1,512}", re.S)
LIST_KINDS = ("collections", "objects", "scenes", "materials")
DETAIL_KINDS = ("collection", "object", "scene", "material")
ITEM_KINDS = ("collection", "object", "scene_objects")
OBJECT_TYPES = ("MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME", "GREASEPENCIL",
                "ARMATURE", "LATTICE", "EMPTY", "LIGHT", "LIGHT_PROBE", "CAMERA", "SPEAKER")
MAX_ITEMS = 50
WORKER_TIMEOUT = 90

# Resource budgets, checked in the preflight before anything is loaded.
BUDGET = {"objects": 2000, "datablocks": 10_000, "base_vertices": 5_000_000, "evaluated_faces": 20_000_000,
          "estimated_bytes": 2 * 1024 ** 3}
FREE_MEMORY_SHARE = 0.5


def _bpy() -> Any:
    import bpy

    return bpy


def _fail(message: str) -> None:
    raise BridgeError("VALIDATION_ERROR", message, status=400)


def _name(value: Any, label: str) -> str:
    if not isinstance(value, str) or not NAME.fullmatch(value):
        _fail(f"{label} must be 1 to 63 characters without control characters.")
    return value


def _binding(args: dict[str, Any], required: bool) -> dict[str, str]:
    op, session = args.get("operation_id"), args.get("expected_session_id")
    if (op is None) != (session is None) or required and op is None:
        _fail("Appending requires operation_id and expected_session_id from blender_get_status.")
    if op is None:
        return {}
    if not isinstance(op, str) or not ID.fullmatch(op) or not isinstance(session, str) or not UUID.fullmatch(session):
        _fail("operation_id or expected_session_id is invalid.")
    return {"operation_id": op, "expected_session_id": session}


def _path(args: dict[str, Any]) -> str:
    value = args.get("relative_path")
    if not isinstance(value, str) or not PATH.fullmatch(value):
        _fail("relative_path is required.")
    return value


def validate(operation: str, args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        _fail("Arguments must be an object.")
    if operation == "inspect_blend":
        extra = set(args) - {"relative_path", "kind", "offset", "limit", "detail"}
        if extra:
            _fail(f"Unknown fields: {', '.join(sorted(extra))}.")
        result: dict[str, Any] = {"relative_path": _path(args)}
        detail = args.get("detail")
        if detail is not None:
            if not isinstance(detail, dict) or set(detail) != {"kind", "name"} or detail["kind"] not in DETAIL_KINDS:
                _fail("detail must be {kind: collection|object|scene|material, name}.")
            if any(key in args for key in ("kind", "offset", "limit")):
                _fail("kind, offset and limit are not used with detail.")
            result["detail"] = {"kind": detail["kind"], "name": _name(detail["name"], "detail.name")}
            return result
        kind = args.get("kind", "objects")
        if kind not in LIST_KINDS:
            _fail(f"kind must be one of: {', '.join(LIST_KINDS)}.")
        offset, limit = args.get("offset", 0), args.get("limit", 50)
        if type(offset) is not int or not 0 <= offset <= 100_000:
            _fail("offset must be an integer from 0 to 100000.")
        if type(limit) is not int or not 1 <= limit <= 200:
            _fail("limit must be an integer from 1 to 200.")
        result.update(kind=kind, offset=offset, limit=limit)
        return result
    if operation == "append":
        allowed = {"relative_path", "items", "target_collection", "offset", "reuse_materials", "exclude_types",
                   "dry_run", "operation_id", "expected_session_id"}
        extra = set(args) - allowed
        if extra:
            _fail(f"Unknown fields: {', '.join(sorted(extra))}.")
        dry = args.get("dry_run", False)
        if type(dry) is not bool:
            _fail("dry_run must be a boolean.")
        result = {"relative_path": _path(args), "dry_run": dry, **_binding(args, not dry)}
        items = args.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
            _fail(f"items must list 1 to {MAX_ITEMS} entries.")
        seen, clean = set(), []
        for item in items:
            if not isinstance(item, dict) or set(item) != {"kind", "name"} or item["kind"] not in ITEM_KINDS:
                _fail("Each item is {kind: collection|object|scene_objects, name}.")
            key = (item["kind"], _name(item["name"], "items.name"))
            if key in seen:
                _fail("items contains a duplicate.")
            seen.add(key)
            clean.append({"kind": key[0], "name": key[1]})
        result["items"] = clean
        target = args.get("target_collection")
        result["target_collection"] = None if target is None else _name(target, "target_collection")
        offset = args.get("offset")
        if offset is not None:
            if not isinstance(offset, list) or len(offset) != 3 or any(
                    type(v) not in (int, float) or not -1e6 <= v <= 1e6 or v != v for v in offset):
                _fail("offset must be [x, y, z] within ±1000000.")
            result["offset"] = [float(v) for v in offset]
        reuse = args.get("reuse_materials", False)
        if type(reuse) is not bool:
            _fail("reuse_materials must be a boolean.")
        result["reuse_materials"] = reuse
        exclude = args.get("exclude_types", [])
        if not isinstance(exclude, list) or len(exclude) > len(OBJECT_TYPES) or any(t not in OBJECT_TYPES for t in exclude) \
                or len(set(exclude)) != len(exclude):
            _fail(f"exclude_types lists distinct object types: {', '.join(OBJECT_TYPES)}.")
        result["exclude_types"] = sorted(exclude)
        return result
    raise BridgeError("UNSUPPORTED_OPERATION", "Operation is not supported.", status=400)


# --------------------------------------------------------------------------- source


def _source(args: dict[str, Any], context: Any) -> tuple[BlendPathResolver, Path]:
    if not context.project_root:
        raise BridgeError("PROJECT_ROOT_NOT_CONFIGURED", "Project root is not configured.", status=409)
    resolver = BlendPathResolver(context.project_root)
    return resolver, resolver.existing_blend(args["relative_path"])


def _worker(context: Any, resolver: BlendPathResolver, source: Path, request: dict[str, Any]) -> dict[str, Any]:
    bpy = _bpy()
    script = Path(__file__).resolve().parent.parent / "append_worker.py"
    with TemporaryDirectory(prefix="bridge-append-", dir=context.temp_dir) as directory:
        folder = Path(directory)
        (folder / "request.json").write_text(json.dumps({**request, "source": str(source), "root": str(resolver.root)}),
                                             encoding="utf-8")
        keys = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE"}
        environment = {key: value for key, value in os.environ.items() if key.upper() in keys}
        environment["BLENDER_USER_RESOURCES"] = str(folder / "profile")
        command = [bpy.app.binary_path, "--background", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "1", "--python", str(script), "--", str(folder / "request.json")]
        try:
            log = os.environ.get("BRIDGE_APPEND_WORKER_LOG")  # Test diagnostics only.
            sink = open(log, "ab") if log else subprocess.DEVNULL
            completed = subprocess.run(command, cwd=folder, env=environment, stdin=subprocess.DEVNULL,
                                       stdout=sink, stderr=sink, timeout=WORKER_TIMEOUT,
                                       check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if log:
                sink.close()
            result_path = folder / "result.json"
            if completed.returncode != 0 or result_path.is_symlink() or not result_path.is_file() \
                    or result_path.stat().st_size > 16 * 1024 * 1024:
                raise OSError(f"worker_exit_{completed.returncode}")
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except subprocess.TimeoutExpired as error:
            raise BridgeError("APPEND_PREFLIGHT_FAILED", "The isolated source inspection timed out.", status=409,
                              details={"timeout_seconds": WORKER_TIMEOUT}) from error
        except (OSError, ValueError) as error:
            cause = str(error) if str(error).startswith("worker_exit_") else type(error).__name__
            raise BridgeError("APPEND_PREFLIGHT_FAILED",
                              "The isolated source inspection failed (unreadable file or memory limit).",
                              status=409, details={"cause": cause}) from error
    if result.get("missing"):
        raise BridgeError("APPEND_ITEM_NOT_FOUND", "Requested items are not local data in the source file.",
                          status=404, details={"missing": result["missing"][:MAX_ITEMS]})
    return result


def _free_memory() -> int | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("available", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                            ("page_available", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                            ("virtual_available", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]

            status = Status()
            status.length = ctypes.sizeof(Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.available)
            return None
        with open("/proc/meminfo", encoding="ascii") as stream:
            for line in stream:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, AttributeError):
        return None
    return None


def _budget(plan: dict[str, Any], budget: dict[str, int] | None = None) -> dict[str, Any]:
    limits = dict(BUDGET if budget is None else budget)
    resources = plan["resources"]
    free = _free_memory()
    measured = {"objects": resources["objects"], "datablocks": resources["datablocks"],
                "base_vertices": resources["base"]["vertices"], "evaluated_faces": resources["evaluated"]["faces"],
                "estimated_bytes": resources["estimated_bytes"]}
    if free is not None:
        limits["estimated_bytes"] = min(limits["estimated_bytes"], int(free * FREE_MEMORY_SHARE))
    exceeded = [{"metric": key, "value": measured[key], "limit": limits[key]}
                for key in limits if measured[key] > limits[key]]
    return {"limits": limits, "measured": measured, "free_memory_bytes": free, "exceeded": exceeded}


# --------------------------------------------------------------------------- inspect


def inspect_blend(args: dict[str, Any], context: Any) -> dict[str, Any]:
    resolver, source = _source(args, context)
    relative = resolver.relative(source)
    if "detail" in args:
        detail = args["detail"]
        if detail["kind"] == "material":
            result = _worker(context, resolver, source, {"material": detail["name"]})
            return {"relative_path": relative, "detail": detail, **result["material"]}
        kind = "scene_objects" if detail["kind"] == "scene" else detail["kind"]
        plan = _worker(context, resolver, source, {"items": [{"kind": kind, "name": detail["name"]}],
                                                   "exclude_types": []})
        return {"relative_path": relative, "detail": detail, **_public_plan(plan), "budget": _budget(plan)}
    bpy = _bpy()
    active = documents.same_file(str(source), bpy.data.filepath)
    if active:
        # Blender refuses libraries.load on the open file: list its saved state in the worker instead.
        names = _worker(context, resolver, source, {"list": args["kind"]})["names"]
    else:
        libraries = {library.session_uid for library in bpy.data.libraries}
        with bpy.data.libraries.load(str(source), link=False) as (available, _loaded):
            names = sorted(getattr(available, args["kind"]))
        for library in list(bpy.data.libraries):
            if library.session_uid not in libraries and library.users == 0:
                bpy.data.libraries.remove(library)
    page = names[args["offset"]:args["offset"] + args["limit"]]
    end = args["offset"] + len(page)
    return {"relative_path": relative, "kind": args["kind"], "total": len(names), "names": page,
            "offset": args["offset"], "truncated": end < len(names), "next_offset": end if end < len(names) else None,
            "file_bytes": source.stat().st_size, "is_active": active}


def _public_plan(plan: dict[str, Any]) -> dict[str, Any]:
    keep = ("selected", "dependencies", "excluded", "kept_despite_filter", "instanced_collections", "trees",
            "materials", "linked_libraries", "warnings", "resources", "object_types")
    out = {key: plan[key] for key in keep}
    out["object_types"] = dict(sorted(plan["object_types"].items())[:500])
    return out


# --------------------------------------------------------------------------- append


def _inventory() -> dict[str, set[int]]:
    return {attr: {item.session_uid for item in collection} for attr, collection in _id_collections()}


def _id_collections() -> list[tuple[str, Any]]:
    bpy = _bpy()
    found = []
    for attr in dir(bpy.data):
        if attr.startswith("_") or attr in {"window_managers", "workspaces", "screens"}:
            continue
        value = getattr(bpy.data, attr, None)
        if hasattr(value, "rna_type") and getattr(value.rna_type, "identifier", "").startswith("BlendData") \
                and hasattr(value, "remove") and hasattr(value, "__iter__"):
            found.append((attr, value))
    return found


def _new_ids(before: dict[str, set[int]]) -> list[Any]:
    created = []
    for attr, collection in _id_collections():
        known = before.get(attr, set())
        created.extend(item for item in collection if item.session_uid not in known)
    return created


def _rollback(before: dict[str, set[int]]) -> bool:
    bpy = _bpy()
    for _ in range(3):
        created = [item for item in _new_ids(before) if item.rna_type.identifier != "Library"]
        libraries = [item for item in _new_ids(before) if item.rna_type.identifier == "Library"]
        try:
            if created:
                bpy.data.batch_remove(created)
            for library in libraries:
                bpy.data.libraries.remove(library)
        except (RuntimeError, ReferenceError):
            pass
        if _inventory() == before:
            return True
    return _inventory() == before


def _target_name(args: dict[str, Any], source: Path) -> str:
    if args.get("target_collection"):
        return args["target_collection"]
    return ("Append " + source.stem)[:63]


def _build_tree(bpy: Any, parent: Any, node: dict[str, Any], mapping: dict[str, Any], placed: set[str],
                created: list[Any]) -> None:
    collection = parent
    if node["name"] is not None:
        collection = bpy.data.collections.new(node["name"])
        created.append(collection)
        flags = node["flags"]
        collection.hide_render = flags["hide_render"]
        collection.hide_viewport = flags["hide_viewport"]
        collection.hide_select = flags["hide_select"]
        collection.color_tag = flags["color_tag"]
        collection.instance_offset = flags["instance_offset"]
        parent.children.link(collection)
    for name in node["objects"]:
        obj = mapping.get(name)
        if obj is not None and obj.name not in collection.objects:
            collection.objects.link(obj)
            placed.add(name)
    for child in node["children"]:
        _build_tree(bpy, collection, child, mapping, placed, created)


def _tree_summary(collection: Any, depth: int = 0) -> dict[str, Any]:
    return {"name": collection.name, "objects": len(collection.objects),
            "children": [_tree_summary(child, depth + 1) for child in collection.children] if depth < 6 else []}


def _source_name(item: Any) -> str:
    weak = getattr(item, "library_weak_reference", None)
    identifier = getattr(weak, "id_name", "") if weak is not None else ""
    return identifier[2:] if len(identifier) > 2 else item.name


def _reuse_materials(bpy: Any, new_materials: list[Any], existing: list[Any],
                     source_fake_users: set[str]) -> list[dict[str, Any]]:
    """Remap copies onto exactly one fingerprint-identical existing material.

    Identity is checked against the existing material's current state, so edits
    since the last save are covered by the fingerprint itself.
    """
    from ..append_fingerprint import material_fingerprint

    report = []
    candidates: dict[str, list[Any]] = {}
    for material in existing:
        if material.library is not None or material.use_fake_user:
            continue
        digest, _ = material_fingerprint(material)
        if digest is not None:
            candidates.setdefault(digest, []).append(material)
    for material in new_materials:
        digest, reason = material_fingerprint(material)
        if digest is None:
            report.append({"name": material.name, "result": "copy", "reason": f"not_provable:{reason}"})
            continue
        if material.use_fake_user or _source_name(material) in source_fake_users:
            report.append({"name": material.name, "result": "copy", "reason": "fake_user"})
            continue
        matches = candidates.get(digest, [])
        if len(matches) != 1:
            report.append({"name": material.name, "result": "copy",
                           "reason": "no_identical_material" if not matches else "several_identical_materials"})
            continue
        target = matches[0]
        name = material.name
        material.user_remap(target)
        bpy.data.materials.remove(material)
        report.append({"name": name, "result": "reused", "reused": target.name, "fingerprint": digest})
    return report


def append(args: dict[str, Any], context: Any) -> dict[str, Any]:
    bpy = _bpy()
    resolver, source = _source(args, context)
    if documents.same_file(str(source), bpy.data.filepath):
        raise BridgeError("SAME_FILE", "The open file cannot be appended to itself.", status=409)
    plan = _worker(context, resolver, source, {"items": args["items"], "exclude_types": args["exclude_types"]})
    if plan["linked_libraries"]:
        raise BridgeError("LINKED_LIBRARY", "The source links other library files; append it after making them local.",
                          status=409, details={"linked_libraries": plan["linked_libraries"]})
    budget = _budget(plan, context_budget(context))
    if budget["exceeded"]:
        raise BridgeError("BUDGET_EXCEEDED", "The append would exceed a resource budget; nothing was loaded.",
                          status=429, details={"exceeded": budget["exceeded"], "top": plan["resources"]["top"]})
    public = _public_plan(plan)
    target_name = _target_name(args, source)
    if args["dry_run"]:
        return {"dry_run": True, "relative_path": resolver.relative(source), "target_collection": target_name,
                "objects": len(plan["objects"]), **public, "budget": budget}
    if not plan["objects"]:
        raise BridgeError("VALIDATION_ERROR", "Nothing left to append after the type filter.", status=400)

    before = _inventory()
    existing_materials = list(bpy.data.materials)
    scene = documents._active_scene()
    try:
        with bpy.data.libraries.load(str(source), link=False) as (available, loaded):
            requested = [name for name in plan["objects"] if name in available.objects]
            loaded.objects = list(requested)  # Blender replaces the names in place.
        mapping = {name: obj for name, obj in zip(requested, loaded.objects) if obj is not None}
        if len(mapping) != len(plan["objects"]):
            raise RuntimeError("Not every planned object was appended")
        created: list[Any] = []
        target = bpy.data.collections.new(target_name)
        created.append(target)
        scene.collection.children.link(target)
        placed: set[str] = set()
        for entry in plan["trees"]:
            _build_tree(bpy, target, entry["tree"], mapping, placed, created)
        roots_selected = [n for n in plan["selected"] if n not in placed]
        for name in roots_selected:
            target.objects.link(mapping[name])
            placed.add(name)
        leftovers = [n for n in plan["objects"] if n not in placed]
        if leftovers:
            dependencies = bpy.data.collections.new("Dependencies")
            created.append(dependencies)
            target.children.link(dependencies)
            for name in leftovers:
                dependencies.objects.link(mapping[name])
        appended_uids = {obj.session_uid for obj in mapping.values()}
        if args.get("offset"):
            for obj in mapping.values():
                if obj.parent is None or obj.parent.session_uid not in appended_uids:
                    obj.location = [a + b for a, b in zip(obj.location, args["offset"])]
        new_materials = [item for item in _new_ids(before) if item.rna_type.identifier == "Material"]
        if args["reuse_materials"]:
            material_report = _reuse_materials(bpy, new_materials, existing_materials,
                                               {m["name"] for m in plan["materials"] if m["fake_user"]})
        else:
            material_report = [{"name": m.name, "result": "copy", "reason": "reuse_materials_off"} for m in new_materials]
        removed_libraries = 0
        for library in [item for item in _new_ids(before) if item.rna_type.identifier == "Library"]:
            bpy.data.libraries.remove(library)
            removed_libraries += 1
        counts = _verify(bpy, mapping, plan)
        bound = sum(1 for obj in mapping.values() for m in obj.modifiers
                    if m.type == "SURFACE_DEFORM" and getattr(m, "is_bound", False))
    except BridgeError:
        if not _rollback(before):
            raise BridgeError("ROLLBACK_INCOMPLETE", "A failed append could not be fully removed.", status=500)
        raise
    except Exception as error:
        if os.environ.get("BRIDGE_APPEND_WORKER_LOG"):  # Test diagnostics only.
            import traceback

            with open(os.environ["BRIDGE_APPEND_WORKER_LOG"], "a", encoding="utf-8") as stream:
                stream.write(traceback.format_exc())
        if not _rollback(before):
            raise BridgeError("ROLLBACK_INCOMPLETE", "A failed append could not be fully removed.", status=500) from error
        raise BridgeError("APPEND_FAILED", "The append failed; every new data-block was removed.", status=409,
                          details={"cause": f"{type(error).__name__}: {str(error)[:160]}"}) from error
    try:
        bpy.ops.ed.undo_push(message="Append via MCP bridge")
    except RuntimeError:
        pass
    warnings = dict(plan["warnings"])
    warnings["surface_deform_bound_after"] = bound
    return {
        "relative_path": resolver.relative(source),
        "target_collection": target.name,
        "objects": [{"source": name, "name": obj.name, "type": obj.type} for name, obj in sorted(mapping.items())][:500],
        "renamed": sum(1 for name, obj in mapping.items() if obj.name != name),
        "dependencies": plan["dependencies"],
        "excluded": plan["excluded"],
        "kept_despite_filter": plan["kept_despite_filter"],
        "instanced_collections": plan["instanced_collections"],
        "tree": _tree_summary(target),
        "materials": material_report,
        "library_entries_removed": removed_libraries,
        "resources": {"estimated": plan["resources"], "measured": counts},
        "warnings": warnings,
    }


def context_budget(context: Any) -> dict[str, int] | None:
    """Test hook: a bridge context may carry tighter budgets (never looser ones)."""
    override = getattr(context, "append_budget", None)
    if not override:
        return None
    return {key: min(int(override.get(key, value)), value) for key, value in BUDGET.items()}


def _verify(bpy: Any, mapping: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    counted, vertices, faces = set(), 0, 0
    for obj in mapping.values():
        data = obj.data
        if obj.type == "MESH" and data is not None and data.session_uid not in counted:
            counted.add(data.session_uid)
            vertices += len(data.vertices)
            faces += len(data.polygons)
    expected_objects = len(plan["objects"])
    if len(mapping) != expected_objects:
        raise RuntimeError("Appended object count differs from the preflight")
    if vertices != plan["resources"]["base"]["vertices"] and not plan["instance_members"]:
        raise RuntimeError("Appended geometry differs from the preflight")
    return {"objects": len(mapping), "base_vertices": vertices, "base_faces": faces}
