"""Scene controls: find and operate a file's central switches without knowing their names.

A control is one of
- ``custom_property``: a numeric, bool or short numeric-array custom property on a
  scene, world, collection, object, light, camera, material or node group;
- ``node_group_value``: a constant node (Value, RGB, Integer, Boolean) that feeds a
  group output of a shader or geometry node group directly;
- ``driver_source``: any other property read by at least two drivers (read-only).

Controls are addressed by ``{id_type, id_name, path}`` or the equivalent
``control_id``; only the path forms in ``PROP_PATH`` and ``NODE_PATH`` exist and
are parsed, never evaluated. Writes are atomic batches with per-entry revisions,
journal rollback, animation and driver protection, and a readback of the drivers
that read each control.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import re
from typing import Any

from ..protocol import BridgeError
from ..transaction import Journal

ID_TYPES = {
    "SCENE": "scenes", "WORLD": "worlds", "COLLECTION": "collections", "OBJECT": "objects",
    "LIGHT": "lights", "CAMERA": "cameras", "MATERIAL": "materials", "NODETREE": "node_groups",
}
# Data collections whose IDs may carry drivers (embedded node trees are added per owner).
DRIVER_OWNERS = (
    "scenes", "worlds", "objects", "meshes", "curves", "lights", "cameras", "materials", "node_groups",
    "shape_keys", "armatures", "textures", "lattices", "metaballs", "speakers", "volumes", "pointclouds",
    "grease_pencils", "linestyles", "particles", "collections",
)
EMBEDDED_TREES = ("materials", "worlds", "lights", "linestyles", "textures")
INTERNAL_PREFIXES = ("_", "mcp_", "bridge_", "h10_", "cycles")
CONST_NODES = {
    "ShaderNodeValue": "outputs[0].default_value",
    "ShaderNodeRGB": "outputs[0].default_value",
    "FunctionNodeInputInt": "integer",
    "FunctionNodeInputBool": "boolean",
}
KINDS = ("custom_property", "node_group_value", "driver_source")
INTERPOLATIONS = ("CONSTANT", "LINEAR", "BEZIER")
SCAN_ID_LIMIT = 20_000
SCAN_DRIVER_LIMIT = 50_000
MAX_BATCH = 32
MAX_EFFECTS = 20
MAX_EFFECT_PROBES = 2_000
LIST_LIMIT = 100
SUMMARY_TOP = 5
UNSET = 1e30
INT32 = 2 ** 31
FRAME_LIMIT = 1_048_574

_QUOTED = r'"((?:[^"\\]|\\.)*)"'
PROP_PATH = re.compile(r'\[(?:"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\')\]')
NODE_PATH = re.compile(r'nodes\[' + _QUOTED + r'\]\.(outputs\[0\]\.default_value|integer|boolean)')
ID_NAME = re.compile(r"[^\x00-\x1f\x7f]{1,255}")
OP_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
REVISION = re.compile(r"[0-9a-f]{20}")

# Test hook only: index of the batch entry whose write raises (never set by requests).
FAULT: dict[str, int | None] = {"fail_at": None}


def _bpy() -> Any:
    import bpy

    return bpy


# --------------------------------------------------------------------------- addresses


def _quote(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _unquote(text: str) -> str:
    return re.sub(r"\\(.)", r"\1", text)


def prop_path(key: str) -> str:
    return "[" + _quote(key) + "]"


def node_path(node: str, attribute: str) -> str:
    return "nodes[" + _quote(node) + "]." + attribute


def parse_path(path: str) -> tuple[str, str, str | None]:
    """Return ("prop", key, None) or ("node", node_name, attribute); anything else is refused."""
    match = PROP_PATH.fullmatch(path)
    if match:
        return "prop", _unquote(match.group(1) if match.group(1) is not None else match.group(2)), None
    match = NODE_PATH.fullmatch(path)
    if match:
        return "node", _unquote(match.group(1)), match.group(2)
    raise BridgeError("CONTROL_NOT_FOUND", "Path is not a supported control path.", status=404,
                      details={"path": path[:200]})


def canonical_path(path: str) -> str:
    kind, name, attribute = parse_path(path)
    return prop_path(name) if kind == "prop" else node_path(name, attribute or "")


def control_id(id_type: str, id_name: str, path: str) -> str:
    raw = json.dumps([id_type, id_name, path], ensure_ascii=False, separators=(",", ":")).encode()
    return "ctl1." + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_control_id(value: str) -> tuple[str, str, str]:
    if not value.startswith("ctl1."):
        _fail("control_id is invalid.")
    body = value[5:]
    try:
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        decoded = json.loads(raw.decode())
    except (binascii.Error, ValueError, UnicodeDecodeError):
        _fail("control_id is invalid.")
    if (not isinstance(decoded, list) or len(decoded) != 3 or not all(isinstance(p, str) for p in decoded)
            or decoded[0] not in ID_TYPES and not decoded[2].startswith("transform:")):
        _fail("control_id is invalid.")
    return decoded[0], decoded[1], decoded[2]


# --------------------------------------------------------------------------- validation


def _fail(message: str) -> None:
    raise BridgeError("VALIDATION_ERROR", message, status=400)


def _keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    extra = set(value) - allowed
    if extra:
        _fail(f"{where}: unknown fields {', '.join(sorted(extra))}.")


def _ref(entry: Any, where: str) -> dict[str, str]:
    if not isinstance(entry, dict):
        _fail(f"{where} must be an object.")
    cid = entry.get("control_id")
    triple = [entry.get(k) for k in ("id_type", "id_name", "path")]
    if cid is not None:
        if any(v is not None for v in triple):
            _fail(f"{where}: pass control_id or id_type/id_name/path, not both.")
        if not isinstance(cid, str) or len(cid) > 2048:
            _fail(f"{where}: control_id is invalid.")
        id_type, id_name, path = decode_control_id(cid)
    else:
        if any(v is None for v in triple):
            _fail(f"{where}: control_id or id_type, id_name and path are required.")
        id_type, id_name, path = triple
        if id_type not in ID_TYPES:
            _fail(f"{where}: id_type must be one of {', '.join(ID_TYPES)}.")
        if not isinstance(id_name, str) or not ID_NAME.fullmatch(id_name):
            _fail(f"{where}: id_name is invalid.")
        if not isinstance(path, str) or not 1 <= len(path) <= 512:
            _fail(f"{where}: path is invalid.")
    return {"id_type": id_type, "id_name": id_name, "path": path}


def _number(value: Any, where: str) -> float | int:
    if type(value) not in (int, float) or isinstance(value, float) and not math.isfinite(value):
        _fail(f"{where} must be a finite number.")
    return value


ACTION_FIELDS = {
    "list": {"kind", "offset", "limit"},
    "get": {"controls"},
    "set": {"changes"},
    "reset": {"changes"},
    "keyframe": {"changes"},
}
CHANGE_FIELDS = {
    "set": {"value", "vector"},
    "reset": set(),
    "keyframe": {"value", "vector", "frame", "interpolation", "remove"},
}
REF_FIELDS = {"control_id", "id_type", "id_name", "path"}


def validate(_operation: str, args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        _fail("Arguments must be an object.")
    action = args.get("action")
    if action not in ACTION_FIELDS:
        _fail("action must be one of: list, get, set, reset, keyframe.")
    writes = action in ("set", "reset", "keyframe")
    _keys(args, {"action", "operation_id", "expected_session_id"} | ACTION_FIELDS[action], "arguments")
    op, session = args.get("operation_id"), args.get("expected_session_id")
    if (op is None) != (session is None) or writes and op is None:
        _fail("Writes require operation_id and expected_session_id from blender_get_status.")
    if op is not None and (not isinstance(op, str) or not OP_ID.fullmatch(op)
                           or not isinstance(session, str) or not UUID.fullmatch(session)):
        _fail("operation_id or expected_session_id is invalid.")
    result: dict[str, Any] = {"action": action}
    if op is not None:
        result.update(operation_id=op, expected_session_id=session)
    if action == "list":
        kind = args.get("kind")
        if kind is not None and kind not in KINDS:
            _fail(f"kind must be one of: {', '.join(KINDS)}.")
        offset, limit = args.get("offset", 0), args.get("limit", 25)
        if type(offset) is not int or not 0 <= offset <= 100_000:
            _fail("offset must be an integer from 0 to 100000.")
        if type(limit) is not int or not 1 <= limit <= LIST_LIMIT:
            _fail(f"limit must be an integer from 1 to {LIST_LIMIT}.")
        result.update(kind=kind, offset=offset, limit=limit)
        return result
    key = "controls" if action == "get" else "changes"
    items = args.get(key)
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BATCH:
        _fail(f"{key} must list 1 to {MAX_BATCH} entries.")
    parsed = []
    for index, entry in enumerate(items):
        where = f"{key}[{index}]"
        if action == "get":
            if isinstance(entry, dict):
                _keys(entry, REF_FIELDS, where)
            parsed.append(_ref(entry, where))
            continue
        if not isinstance(entry, dict):
            _fail(f"{where} must be an object.")
        _keys(entry, REF_FIELDS | {"expected_revision"} | CHANGE_FIELDS[action], where)
        item: dict[str, Any] = _ref(entry, where)
        revision = entry.get("expected_revision")
        if not isinstance(revision, str) or not REVISION.fullmatch(revision):
            _fail(f"{where}: expected_revision from list or get is required.")
        item["expected_revision"] = revision
        if "value" in entry and "vector" in entry:
            _fail(f"{where}: pass value or vector, not both.")
        if "value" in entry:
            value = entry["value"]
            item["value"] = value if type(value) is bool else _number(value, f"{where}.value")
        if "vector" in entry:
            vector = entry["vector"]
            if not isinstance(vector, list) or not 2 <= len(vector) <= 4:
                _fail(f"{where}.vector must have 2 to 4 numbers.")
            item["vector"] = [_number(v, f"{where}.vector") for v in vector]
        if action == "set" and "value" not in item and "vector" not in item:
            _fail(f"{where}: value or vector is required.")
        if action == "keyframe":
            frame = entry.get("frame")
            if type(frame) is not int or abs(frame) > FRAME_LIMIT:
                _fail(f"{where}.frame must be an integer frame.")
            item["frame"] = frame
            remove = entry.get("remove", False)
            if type(remove) is not bool:
                _fail(f"{where}.remove must be a boolean.")
            item["remove"] = remove
            interpolation = entry.get("interpolation")
            if remove and (interpolation is not None or "value" in item or "vector" in item):
                _fail(f"{where}: remove takes no value, vector or interpolation.")
            if interpolation is not None and interpolation not in INTERPOLATIONS:
                _fail(f"{where}.interpolation must be one of: {', '.join(INTERPOLATIONS)}.")
            if not remove:
                # Normalized args are validated again after admission, so remove gets no default.
                item["interpolation"] = interpolation or "CONSTANT"
        parsed.append(item)
    result[key] = parsed
    return result


# --------------------------------------------------------------------------- scanning


def _internal(key: str) -> bool:
    return key.startswith(INTERNAL_PREFIXES)


def _plain(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if hasattr(value, "to_list"):
        return value.to_list()
    try:
        return [v for v in value]
    except TypeError:
        return value


def _prop_type(value: Any) -> str | None:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if hasattr(value, "to_list") and not hasattr(value, "keys"):
        items = value.to_list()
        if 2 <= len(items) <= 4 and all(type(v) in (int, float) for v in items):
            return "vector"
    return None


def _ui_data(owner: Any, key: str, kind: str) -> dict[str, Any]:
    """Author-defined UI data of a custom property; probing never leaves new UI data behind."""
    try:
        manager = owner.id_properties_ui(key)
        data = manager.as_dict()
    except (TypeError, AttributeError, RuntimeError, KeyError):
        return {}
    def unset(value: Any, low: bool) -> bool:
        if value is None:
            return True
        limit = INT32 - 1 if kind == "int" else UNSET
        return value <= -limit if low else value >= limit
    ranged = {k: data.get(k) for k in ("min", "max", "soft_min", "soft_max")
              if k in data and not unset(data.get(k), k.endswith("min"))}
    description = data.get("description") or ""
    authored = bool(description) or bool(ranged)
    if not authored and data.get("subtype") in ("NONE", None):
        default = data.get("default")
        if not default or default in (0, 0.0, False) or isinstance(default, list) and not any(default):
            try:
                manager.clear()
            except (TypeError, AttributeError, RuntimeError):
                pass
    return {"authored": authored, "description": description, "ranged": ranged,
            "default": data.get("default"), "subtype": data.get("subtype")}


class Scan:
    """One pass over the file: controls, driver readers and node-group users."""

    def __init__(self) -> None:
        bpy = _bpy()
        self.ids_seen = 0
        self.drivers_seen = 0
        self.truncated = False
        self.readers: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        self.controls: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._scan_drivers(bpy)
        self._scan_properties(bpy)
        self._scan_node_groups(bpy)
        self._scan_driver_sources()

    # -- drivers ----------------------------------------------------------
    def _owners(self, bpy: Any):
        for attr in DRIVER_OWNERS:
            for idb in getattr(bpy.data, attr, ()):
                yield attr, idb, idb, ""
                if attr in EMBEDDED_TREES:
                    tree = getattr(idb, "node_tree", None)
                    if tree is not None:
                        yield attr, idb, tree, "node_tree."

    def _scan_drivers(self, bpy: Any) -> None:
        for attr, label_id, anim_id, prefix in self._owners(bpy):
            self.ids_seen += 1
            if self.ids_seen > SCAN_ID_LIMIT:
                self.truncated = True
                return
            ad = getattr(anim_id, "animation_data", None)
            if ad is None:
                continue
            for fc in ad.drivers:
                self.drivers_seen += 1
                if self.drivers_seen > SCAN_DRIVER_LIMIT:
                    self.truncated = True
                    return
                sources = set()
                for var in fc.driver.variables:
                    for target in var.targets:
                        source = self._source(var, target)
                        if source is not None:
                            sources.add(source)
                reader = {"id_type": _id_type(label_id), "id_name": label_id.name, "owner_attr": attr,
                          "path": prefix + fc.data_path, "index": fc.array_index}
                for source in sources:
                    self.readers.setdefault(source, []).append(reader)

    @staticmethod
    def _source(var: Any, target: Any) -> tuple[str, str, str] | None:
        idb = getattr(target, "id", None)
        if idb is None:
            return None
        id_type = _id_type(idb)
        if var.type == "SINGLE_PROP":
            path = target.data_path or ""
            try:
                path = canonical_path(path)
            except BridgeError:
                pass
            return id_type, idb.name, path
        if var.type in ("TRANSFORMS", "LOC_DIFF", "ROTATION_DIFF"):
            return id_type, idb.name, "transform:" + str(getattr(target, "transform_type", var.type))
        return None

    # -- custom properties ------------------------------------------------
    def _scan_properties(self, bpy: Any) -> None:
        for id_type, attr in ID_TYPES.items():
            for idb in getattr(bpy.data, attr, ()):
                try:
                    keys = list(idb.keys())
                except TypeError:
                    continue
                for key in keys:
                    if _internal(key):
                        continue
                    kind = _prop_type(idb[key])
                    if kind is None:
                        continue
                    path = prop_path(key)
                    readers = self.readers.get((id_type, idb.name, path), [])
                    self.controls[(id_type, idb.name, path)] = {
                        "kind": "custom_property", "id_type": id_type, "id_name": idb.name, "path": path,
                        "label": key, "value_type": kind, "id": idb, "readers": readers,
                        "users": [], "reach": len(readers),
                    }

    # -- node groups ------------------------------------------------------
    def _scan_node_groups(self, bpy: Any) -> None:
        users = _group_users(bpy)
        for tree in bpy.data.node_groups:
            if tree.bl_idname not in ("ShaderNodeTree", "GeometryNodeTree"):
                continue
            if tree.get("bridge_control") is False or tree.get("bridge_control") == 0:
                continue
            outputs = [n for n in tree.nodes if n.bl_idname == "NodeGroupOutput"]
            seen = set()
            for link in tree.links:
                if link.to_node not in outputs or link.from_node.name in seen:
                    continue
                node = link.from_node
                attribute = CONST_NODES.get(node.bl_idname)
                if attribute is None or any(s.is_linked for s in node.inputs):
                    continue
                seen.add(node.name)
                path = node_path(node.name, attribute)
                tree_users = users.get(tree.name, [])
                readers = self.readers.get(("NODETREE", tree.name, path), [])
                self.controls[("NODETREE", tree.name, path)] = {
                    "kind": "node_group_value", "id_type": "NODETREE", "id_name": tree.name, "path": path,
                    "label": node.label or node.name, "value_type": _node_type(node), "id": tree,
                    "node": node, "readers": readers, "users": tree_users,
                    "reach": len(tree_users) + len(readers),
                }

    # -- other driver inputs ---------------------------------------------
    def _scan_driver_sources(self) -> None:
        for source, readers in self.readers.items():
            if source in self.controls or len(readers) < 2:
                continue
            id_type, id_name, path = source
            self.controls[source] = {
                "kind": "driver_source", "id_type": id_type, "id_name": id_name, "path": path,
                "label": f"{id_name} {path}", "value_type": None, "id": None, "readers": readers,
                "users": [], "reach": len(readers),
            }

    def ranked(self) -> list[dict[str, Any]]:
        def priority(c: dict[str, Any]) -> int:
            if c["reach"] <= 0:
                return 0
            if c["kind"] == "driver_source":
                return 1
            return 3 if c["id_type"] in ("SCENE", "WORLD") else 2
        return sorted(self.controls.values(),
                      key=lambda c: (-priority(c), -c["reach"], c["id_type"], c["id_name"], c["path"]))


def _id_type(idb: Any) -> str:
    value = getattr(idb, "id_type", None)
    if value:
        return str(value)
    return type(idb).__name__.upper()


def _node_type(node: Any) -> str:
    if node.bl_idname == "ShaderNodeRGB":
        return "color"
    if node.bl_idname == "FunctionNodeInputInt":
        return "int"
    if node.bl_idname == "FunctionNodeInputBool":
        return "bool"
    return "float"


def _group_users(bpy: Any) -> dict[str, list[dict[str, str]]]:
    """Materials, worlds, objects and groups that use each node group, directly or nested."""
    parents: dict[str, set[tuple[str, str]]] = {}
    def visit(tree: Any, owner: tuple[str, str]) -> None:
        for node in getattr(tree, "nodes", ()):
            group = getattr(node, "node_tree", None) if node.bl_idname.endswith("Group") else None
            if group is not None:
                parents.setdefault(group.name, set()).add(owner)
    for mat in bpy.data.materials:
        if mat.node_tree is not None:
            visit(mat.node_tree, ("MATERIAL", mat.name))
    for world in bpy.data.worlds:
        if world.node_tree is not None:
            visit(world.node_tree, ("WORLD", world.name))
    for group in bpy.data.node_groups:
        visit(group, ("NODETREE", group.name))
    for obj in bpy.data.objects:
        for mod in getattr(obj, "modifiers", ()):
            group = getattr(mod, "node_group", None)
            if mod.type == "NODES" and group is not None:
                parents.setdefault(group.name, set()).add(("OBJECT", obj.name))
    result: dict[str, list[dict[str, str]]] = {}
    for name in parents:
        found: set[tuple[str, str]] = set()
        stack, seen = [name], {name}
        while stack:
            for owner in parents.get(stack.pop(), ()):
                if owner[0] == "NODETREE":
                    if owner[1] not in seen:
                        seen.add(owner[1])
                        stack.append(owner[1])
                else:
                    found.add(owner)
        result[name] = [{"id_type": t, "id_name": n} for t, n in sorted(found)]
    return result


# --------------------------------------------------------------------------- control state


def _value(control: dict[str, Any]) -> Any:
    if control["kind"] == "custom_property":
        return _plain(control["id"][control["label"]])
    if control["kind"] == "node_group_value":
        node = control["node"]
        attribute = parse_path(control["path"])[2] or ""
        raw = node.outputs[0].default_value if attribute.startswith("outputs") else getattr(node, attribute)
        return _plain(raw)
    return None


def _round(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, list):
        return [_round(v) for v in value]
    return value


def _channelbag(ad: Any) -> Any:
    action = getattr(ad, "action", None)
    if action is None:
        return None
    slot = getattr(ad, "action_slot", None)
    for layer in getattr(action, "layers", ()):
        for strip in layer.strips:
            try:
                bag = strip.channelbag(slot) if slot is not None else None
            except (TypeError, RuntimeError):
                bag = None
            if bag is not None:
                return bag
    return None


def _fcurves(owner: Any, path: str) -> list[Any]:
    ad = getattr(owner, "animation_data", None)
    if ad is None:
        return []
    bag = _channelbag(ad)
    curves = bag.fcurves if bag is not None else getattr(getattr(ad, "action", None), "fcurves", ())
    return sorted((fc for fc in curves if fc.data_path == path), key=lambda fc: fc.array_index)


def _nla_touches(ad: Any, path: str) -> bool:
    for track in getattr(ad, "nla_tracks", ()):
        for strip in track.strips:
            action = getattr(strip, "action", None)
            if action is None:
                continue
            for layer in getattr(action, "layers", ()):
                for lstrip in layer.strips:
                    for bag in getattr(lstrip, "channelbags", ()):
                        if any(fc.data_path == path for fc in bag.fcurves):
                            return True
    return False


def _keys_of(fc: Any) -> list[Any]:
    return [[round(k.co[0], 4), round(k.co[1], 6), k.interpolation] for k in fc.keyframe_points]


def animation_state(control: dict[str, Any]) -> dict[str, Any]:
    owner = control["id"]
    if owner is None:
        return {"state": "none"}
    ad = getattr(owner, "animation_data", None)
    if ad is None:
        return {"state": "none"}
    path = control["path"]
    if any(fc.data_path == path for fc in ad.drivers):
        return {"state": "driven"}
    curves = _fcurves(owner, path)
    action = getattr(ad, "action", None)
    info: dict[str, Any] = {"state": "none"}
    if curves:
        keys = [_keys_of(fc) for fc in curves]
        info = {"state": "keyframed", "key_count": sum(len(k) for k in keys),
                "interpolations": sorted({k[2] for ks in keys for k in ks}),
                "frames": sorted({k[0] for ks in keys for k in ks})[:20]}
    elif _nla_touches(ad, path):
        info = {"state": "nla"}
    if action is not None:
        info["action"] = action.name
        info["action_users"] = action.users
    if len(getattr(ad, "nla_tracks", ())) or getattr(ad, "use_tweak_mode", False):
        info["nla_tracks"] = len(ad.nla_tracks)
    return info


def _range(control: dict[str, Any], ui: dict[str, Any]) -> dict[str, Any]:
    ranged = ui.get("ranged", {})
    out = {k: _round(v) for k, v in ranged.items()}
    if control["value_type"] == "bool":
        out = {"min": 0, "max": 1}
    return out


def _default(control: dict[str, Any], ui: dict[str, Any]) -> tuple[Any, str | None]:
    if control["kind"] == "custom_property":
        if not ui.get("authored"):
            return None, None
        default = ui.get("default")
        if default is None:
            return None, None
        if control["value_type"] == "bool":
            return bool(default), "ui"
        if control["value_type"] == "vector":
            current = _value(control)
            if not isinstance(default, list) or len(default) != len(current):
                return None, None
        if _in_range(control, ui, default):
            return _round(default), "ui"
        return None, None
    if control["kind"] == "node_group_value":
        raw = control["node"].get("default")
        if raw is None:
            return None, None
        value = _plain(raw)
        try:
            _coerce(control, {}, value)
        except BridgeError:
            return None, None
        return _round(value), "node"
    return None, None


def _in_range(control: dict[str, Any], ui: dict[str, Any], value: Any) -> bool:
    ranged = ui.get("ranged", {})
    lo, hi = ranged.get("min"), ranged.get("max")
    values = value if isinstance(value, list) else [value]
    for v in values:
        if type(v) not in (int, float, bool):
            return False
        if lo is not None and v < lo - 1e-9 or hi is not None and v > hi + 1e-9:
            return False
    return True


def _coerce(control: dict[str, Any], ui: dict[str, Any], raw: Any) -> Any:
    kind = control["value_type"]
    def bad(message: str) -> None:
        raise BridgeError("CONTROL_OUT_OF_RANGE", message, status=400, details={"value_type": kind})
    if kind == "bool":
        if raw in (True, False, 0, 1) and type(raw) in (bool, int, float):
            return bool(raw)
        bad("A bool control takes true/false or 0/1.")
    if kind in ("vector", "color"):
        current = _value(control)
        if not isinstance(raw, list) or len(raw) != len(current):
            bad(f"This control takes a vector of {len(current)} numbers.")
        values = [float(v) for v in raw]
    elif isinstance(raw, list) or type(raw) is bool:
        bad("This control takes a single number.")
    elif kind == "int":
        if float(raw) != int(raw) or abs(raw) >= INT32:
            bad("This control takes an integer.")
        values = [int(raw)]
    else:
        values = [float(raw)]
    if not _in_range(control, ui, values):
        bad("Value is outside the control's min/max.")
    return values if kind in ("vector", "color") else values[0]


def revision(control: dict[str, Any], value: Any = None, anim: dict[str, Any] | None = None,
             ui: dict[str, Any] | None = None) -> str:
    owner = control["id"]
    curves = [(fc.array_index, _keys_of(fc), [(list(k.handle_left), list(k.handle_right), k.easing)
                                            for k in fc.keyframe_points]) for fc in _fcurves(owner, control["path"])] if owner is not None else []
    payload = [control["id_type"], control["id_name"], control["path"],
               _round(_value(control)) if value is None else _round(value),
               (ui or {}).get("ranged"), (anim or animation_state(control))["state"], curves]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(raw).hexdigest()[:20]


def _read_only(control: dict[str, Any]) -> bool:
    owner = control["id"]
    return control["kind"] == "driver_source" or owner is None or getattr(owner, "library", None) is not None \
        or getattr(owner, "override_library", None) is not None


def describe(control: dict[str, Any], full: bool = False) -> dict[str, Any]:
    ui = _ui_data(control["id"], control["label"], control["value_type"] or "") \
        if control["kind"] == "custom_property" else {}
    anim = animation_state(control)
    default, source = _default(control, ui)
    readers, users = control["readers"], control["users"]
    types: dict[str, int] = {}
    for item in readers + users:
        types[item["id_type"]] = types.get(item["id_type"], 0) + 1
    out: dict[str, Any] = {
        "control_id": control_id(control["id_type"], control["id_name"], control["path"]),
        "kind": control["kind"], "id_type": control["id_type"], "id_name": control["id_name"],
        "path": control["path"], "label": control["label"], "type": control["value_type"],
        "value": _round(_value(control)), "default": default, "default_source": source,
        "animation": anim["state"], "read_only": _read_only(control), "reach": control["reach"],
        "dependents": {"drivers": len(readers), "users": len(users), "types": types,
                       "examples": [{"id_type": r["id_type"], "id_name": r["id_name"],
                                     **({"path": r["path"]} if "path" in r else {})}
                                    for r in (readers + users)[: 5]]},
    }
    if control["kind"] == "custom_property":
        out.update(_range(control, ui))
        out["description"] = ui.get("description", "")
        if ui.get("subtype") not in (None, "NONE"):
            out["subtype"] = ui["subtype"]
    elif control["kind"] == "node_group_value":
        out["description"] = getattr(control["id"], "description", "") or ""
        out["node"] = control["node"].name
    if control["kind"] != "driver_source":
        out["revision"] = revision(control, anim=anim, ui=ui)
    if full:
        out["animation_detail"] = anim
        out["readers"] = [{"id_type": r["id_type"], "id_name": r["id_name"], "path": r["path"], "index": r["index"]}
                          for r in readers[:50]]
        out["readers_truncated"] = len(readers) > 50
        out["users"] = users[:50]
        out["users_truncated"] = len(users) > 50
    return out


# --------------------------------------------------------------------------- read actions


def summary(limit: int = SUMMARY_TOP) -> dict[str, Any]:
    """Compact overview for blender_get_status; never raises."""
    try:
        scan = Scan()
        ranked = [c for c in scan.ranked() if c["kind"] != "driver_source" or c["reach"] >= 2]
        return {"count": len(ranked), "scan_truncated": scan.truncated,
                "top": [{"label": c["label"], "kind": c["kind"], "id_type": c["id_type"], "id_name": c["id_name"],
                         "reach": c["reach"]} for c in ranked[:limit]]}
    except Exception as exc:  # noqa: BLE001 - status must stay available.
        return {"count": None, "error": type(exc).__name__}


def _list(args: dict[str, Any]) -> dict[str, Any]:
    scan = Scan()
    ranked = scan.ranked()
    if args.get("kind"):
        ranked = [c for c in ranked if c["kind"] == args["kind"]]
    offset, limit = args["offset"], args["limit"]
    page = ranked[offset: offset + limit]
    more = offset + limit < len(ranked)
    return {"action": "list", "total": len(ranked), "offset": offset, "returned": len(page),
            "controls": [describe(c) for c in page], "truncated": more or scan.truncated,
            "next_offset": offset + limit if more else None, "scan_truncated": scan.truncated,
            "scanned": {"ids": min(scan.ids_seen, SCAN_ID_LIMIT), "drivers": min(scan.drivers_seen, SCAN_DRIVER_LIMIT)}}


def _resolve(scan: Scan, ref: dict[str, str]) -> dict[str, Any]:
    id_type, id_name, path = ref["id_type"], ref["id_name"], ref["path"]
    if not path.startswith("transform:"):
        try:
            path = canonical_path(path)
        except BridgeError:
            pass
    control = scan.controls.get((id_type, id_name, path))
    if control is None:
        raise BridgeError("CONTROL_NOT_FOUND", "No control exists at this address.", status=404,
                          details={"id_type": id_type, "id_name": id_name, "path": path[:200]})
    return control


def _get(args: dict[str, Any]) -> dict[str, Any]:
    scan = Scan()
    rows = []
    for ref in args["controls"]:
        try:
            rows.append(describe(_resolve(scan, ref), full=True))
        except BridgeError as exc:
            rows.append({"error": {"code": exc.code, "message": exc.message}, **ref})
    return {"action": "get", "controls": rows, "scan_truncated": scan.truncated}


# --------------------------------------------------------------------------- write actions


class _Entry:
    def __init__(self, index: int, item: dict[str, Any], control: dict[str, Any]):
        self.index, self.item, self.control = index, item, control
        self.ui = _ui_data(control["id"], control["label"], control["value_type"] or "") \
            if control["kind"] == "custom_property" else {}
        self.anim = animation_state(control)
        self.before = _value(control)
        self.revision = revision(control, anim=self.anim, ui=self.ui)
        self.target: Any = None


def _reject(code: str, message: str, entry_index: int, **details: Any) -> dict[str, Any]:
    return {"index": entry_index, "code": code, "message": message, **details}


def _check(action: str, entry: _Entry) -> dict[str, Any] | None:
    control, item, i = entry.control, entry.item, entry.index
    if control["kind"] == "driver_source":
        return _reject("CONTROL_TYPE_UNSUPPORTED", "Driver inputs are read-only in 1.8.0.", i)
    if _read_only(control):
        return _reject("CONTROL_READ_ONLY", "The control belongs to linked or library data.", i)
    if item["expected_revision"] != entry.revision:
        return _reject("CONTROL_REVISION_CONFLICT", "The control changed since it was read.", i,
                       current_revision=entry.revision, current_value=_round(entry.before))
    state = entry.anim["state"]
    if state == "driven":
        return _reject("CONTROL_DRIVEN", "A driver sets this control; a written value would be overwritten.", i)
    if action in ("set", "reset") and state in ("keyframed", "nla"):
        return _reject("CONTROL_ANIMATED", "The control is animated; use action keyframe instead.", i,
                       animation=entry.anim)
    if action == "keyframe":
        ad = getattr(control["id"], "animation_data", None)
        if ad is not None and (len(ad.nla_tracks) or getattr(ad, "use_tweak_mode", False)):
            return _reject("CONTROL_NLA", "NLA tracks or tweak mode are present; keys are not added there.", i)
        action_data = getattr(ad, "action", None) if ad is not None else None
        if action_data is not None and action_data.users > 1:
            return _reject("CONTROL_ACTION_SHARED", "The action is shared with other data-blocks.", i,
                           action=action_data.name, users=action_data.users)
        if item["remove"]:
            if not any(abs(k.co[0] - item["frame"]) < 1e-4 for fc in _fcurves(control["id"], control["path"])
                       for k in fc.keyframe_points):
                return _reject("CONTROL_NOT_FOUND", "No key exists at this frame.", i, frame=item["frame"])
            return None
    try:
        if action == "reset":
            default, source = _default(control, entry.ui)
            if source is None:
                return _reject("CONTROL_NO_DEFAULT", "The control has no clearly defined default value.", i)
            entry.target = _coerce(control, entry.ui, default)
        elif "value" in item or "vector" in item:
            entry.target = _coerce(control, entry.ui, item.get("vector", item.get("value")))
        else:
            entry.target = entry.before
    except BridgeError as exc:
        return _reject(exc.code, exc.message, i)
    return None


def _write_value(control: dict[str, Any], value: Any, ui: dict[str, Any]) -> None:
    owner = control["id"]
    if control["kind"] == "custom_property":
        key = control["label"]
        current = owner[key]
        if isinstance(value, list):
            for index, item in enumerate(value):
                current[index] = item
        elif control["value_type"] == "int":
            owner[key] = int(value)
        elif control["value_type"] == "bool":
            owner[key] = bool(value)
        else:
            owner[key] = float(value)
        if ui.get("authored") and "ranged" in ui:
            _restore_ui(owner, key, ui)
        owner.update_tag()
        return
    node = control["node"]
    attribute = parse_path(control["path"])[2] or ""
    if attribute.startswith("outputs"):
        node.outputs[0].default_value = value
    else:
        setattr(node, attribute, value)
    owner.update_tag()


def _restore_ui(owner: Any, key: str, ui: dict[str, Any]) -> None:
    """Keep author UI data if Blender replaced the property on assignment."""
    try:
        manager = owner.id_properties_ui(key)
        now = manager.as_dict()
        if (now.get("description") or "") != ui.get("description", "") or any(
                now.get(k) != v for k, v in ui.get("ranged", {}).items()):
            manager.update(description=ui.get("description", ""), **ui.get("ranged", {}))
            if ui.get("default") is not None:
                manager.update(default=ui["default"])
    except (TypeError, AttributeError, RuntimeError, KeyError):
        pass


def _probe(readers: list[dict[str, Any]], budget: list[int]) -> list[dict[str, Any]]:
    bpy = _bpy()
    graph = bpy.context.evaluated_depsgraph_get()
    rows = []
    for reader in readers:
        if budget[0] <= 0:
            break
        budget[0] -= 1
        collection = getattr(bpy.data, reader["owner_attr"], None)
        idb = collection.get(reader["id_name"]) if collection is not None else None
        value = None
        if idb is not None:
            try:
                value = idb.evaluated_get(graph).path_resolve(reader["path"])
                if hasattr(value, "__len__") and not isinstance(value, str):
                    value = value[reader["index"]]
                value = _round(_plain(value))
            except (ValueError, AttributeError, IndexError, TypeError, RuntimeError):
                value = None
        rows.append({"id_type": reader["id_type"], "id_name": reader["id_name"], "path": reader["path"],
                     "index": reader["index"], "value": value})
    return rows


class _AnimSnapshot:
    """Everything needed to undo one keyframe write on one owner and path."""

    def __init__(self, owner: Any, path: str):
        ad = getattr(owner, "animation_data", None)
        self.owner, self.path = owner, path
        self.had_ad = ad is not None
        self.action = getattr(ad, "action", None) if ad is not None else None
        self.action_names = set(_bpy().data.actions.keys())
        self.curves = {fc.array_index: [self._key(k) for k in fc.keyframe_points] for fc in _fcurves(owner, path)}

    @staticmethod
    def _key(k: Any) -> dict[str, Any]:
        return {"co": tuple(k.co), "interpolation": k.interpolation, "easing": k.easing,
                "handle_left": tuple(k.handle_left), "handle_right": tuple(k.handle_right),
                "handle_left_type": k.handle_left_type, "handle_right_type": k.handle_right_type,
                "type": k.type}

    def restore(self) -> None:
        bpy = _bpy()
        ad = getattr(self.owner, "animation_data", None)
        if ad is not None and ad.action is not None and ad.action != self.action:
            created = ad.action
            ad.action = self.action
            if created.name not in self.action_names and created.users == 0:
                bpy.data.actions.remove(created)
        if not self.had_ad:
            if ad is not None and not ad.drivers and not len(ad.nla_tracks):
                self.owner.animation_data_clear()
            return
        bag = _channelbag(ad) if ad is not None else None
        for fc in _fcurves(self.owner, self.path):
            if fc.array_index not in self.curves and bag is not None:
                bag.fcurves.remove(fc)
        for fc in _fcurves(self.owner, self.path):
            keys = self.curves.get(fc.array_index)
            if keys is None:
                continue
            fc.keyframe_points.clear()
            fc.keyframe_points.add(len(keys))
            for point, data in zip(fc.keyframe_points, keys):
                point.co = data["co"]
                point.interpolation = data["interpolation"]
                point.easing = data["easing"]
                point.handle_left_type = data["handle_left_type"]
                point.handle_right_type = data["handle_right_type"]
                point.handle_left = data["handle_left"]
                point.handle_right = data["handle_right"]
                point.type = data["type"]
            fc.update()
        if bag is not None:
            for index in self.curves:
                if not any(fc.array_index == index for fc in _fcurves(self.owner, self.path)):
                    fc = bag.fcurves.new(self.path, index=index)
                    keys = self.curves[index]
                    fc.keyframe_points.add(len(keys))
                    for point, data in zip(fc.keyframe_points, keys):
                        point.co = data["co"]
                        point.interpolation = data["interpolation"]


def _keyframe(entry: _Entry) -> dict[str, Any]:
    control, item = entry.control, entry.item
    owner, path = control["id"], control["path"]
    scene = _bpy().context.scene
    if item["remove"]:
        removed = 0
        for fc in _fcurves(owner, path):
            for point in list(fc.keyframe_points):
                if abs(point.co[0] - item["frame"]) < 1e-4:
                    fc.keyframe_points.remove(point)
                    removed += 1
                    break
        bag = _channelbag(owner.animation_data)
        for fc in _fcurves(owner, path):
            if not len(fc.keyframe_points) and bag is not None:
                bag.fcurves.remove(fc)
        _settle(control, scene)
        return {"removed_keys": removed}
    had_action = getattr(getattr(owner, "animation_data", None), "action", None) is not None
    _write_value(control, entry.target, entry.ui)
    if not owner.keyframe_insert(path, frame=item["frame"]):
        raise RuntimeError("keyframe_insert failed")
    for fc in _fcurves(owner, path):
        for point in fc.keyframe_points:
            if abs(point.co[0] - item["frame"]) < 1e-4:
                point.interpolation = item["interpolation"]
        fc.update()
    action = owner.animation_data.action
    if not had_action and action is not None:
        action.name = f"{owner.name} Controls"
        action["mcp_controls"] = True
    _settle(control, scene)
    return {"created_action": None if had_action else action.name}


def _settle(control: dict[str, Any], scene: Any) -> None:
    """Make the stored value match the animation at the current frame without changing the frame."""
    curves = _fcurves(control["id"], control["path"])
    if not curves:
        return
    frame = scene.frame_current + scene.frame_subframe
    values = [fc.evaluate(frame) for fc in curves]
    kind = control["value_type"]
    if kind in ("vector", "color"):
        current = _value(control)
        for fc, v in zip(curves, values):
            current[fc.array_index] = v
        value: Any = current
    elif kind == "int":
        value = int(round(values[0]))
    elif kind == "bool":
        value = values[0] >= 0.5
    else:
        value = values[0]
    _write_value(control, value, {})


def _ensure_control_scope(bpy: Any, control: dict[str, Any]) -> None:
    """Controls on objects (and on data only objects use) obey the scene boundary.

    World, material, node group, scene and collection controls are file-wide by design.
    """
    from ..scene_scope import ensure_unshared, scene_object

    id_type, name = control["id_type"], control["id_name"]
    if id_type == "OBJECT":
        ensure_unshared(scene_object(name), action="change a control of")
    elif id_type in ("LIGHT", "CAMERA"):
        data = getattr(bpy.data, ID_TYPES[id_type]).get(name)
        for obj in bpy.data.objects:
            if getattr(obj, "data", None) is data:
                ensure_unshared(obj, action="change a control of the data of")
                if bpy.context.scene not in obj.users_scene:
                    scene_object(obj.name)  # raises: not in the active scene


def _write(args: dict[str, Any]) -> dict[str, Any]:
    bpy = _bpy()
    action = args["action"]
    scan = Scan()
    entries: list[_Entry] = []
    failures: list[dict[str, Any]] = []
    for index, item in enumerate(args["changes"]):
        try:
            control = _resolve(scan, item)
        except BridgeError as exc:
            failures.append(_reject(exc.code, exc.message, index))
            continue
        try:
            _ensure_control_scope(bpy, control)
        except BridgeError as exc:
            failures.append(_reject(exc.code, exc.message, index))
            continue
        entries.append(_Entry(index, item, control))
    seen: dict[tuple[Any, ...], int] = {}
    for entry in entries:
        c = entry.control
        key: tuple[Any, ...] = (c["id_type"], c["id_name"], c["path"])
        if action == "keyframe":
            key = key + (entry.item["frame"],)
        if key in seen:
            failures.append(_reject("VALIDATION_ERROR", f"Duplicate of entry {seen[key]} in this batch.", entry.index))
            continue
        seen[key] = entry.index
        problem = _check(action, entry)
        if problem:
            failures.append(problem)
    if failures:
        failures.sort(key=lambda f: f["index"])
        if len(args["changes"]) == 1:
            first = failures[0]
            raise BridgeError(first["code"], first["message"], status=_status(first["code"]),
                              details={k: v for k, v in first.items() if k not in ("code", "message")})
        raise BridgeError("CONTROL_BATCH_REJECTED", "No change was made; see entries.", status=409,
                          details={"entries": failures})
    budget = [MAX_EFFECT_PROBES]
    readers_before = {e.index: _probe(e.control["readers"], budget) for e in entries}
    scene = bpy.context.scene
    frame = (scene.frame_current, scene.frame_subframe)
    outcomes: dict[int, dict[str, Any]] = {}
    try:
        with Journal() as journal:
            for position, entry in enumerate(entries):
                control = entry.control
                before, ui = entry.before, entry.ui
                if action == "keyframe":
                    snapshot = _AnimSnapshot(control["id"], control["path"])
                    def undo(snapshot=snapshot, control=control, before=before, ui=ui) -> None:
                        snapshot.restore()
                        _write_value(control, before, ui)
                    journal.rollback_with(f"keyframe {control['label']}", undo)
                else:
                    journal.rollback_with(f"value {control['label']}",
                                          lambda control=control, before=before, ui=ui: _write_value(control, before, ui))
                if FAULT["fail_at"] == position:
                    raise RuntimeError("injected fault")
                if action == "keyframe":
                    outcomes[entry.index] = _keyframe(entry)
                else:
                    _write_value(control, entry.target, ui)
                    outcomes[entry.index] = {}
            journal.commit()
    except BridgeError:
        raise
    except Exception as exc:  # noqa: BLE001 - every write failure is rolled back and reported.
        scan_after = Scan()
        broken = []
        for entry in entries:
            control = scan_after.controls.get((entry.control["id_type"], entry.control["id_name"], entry.control["path"]))
            if control is None:
                broken.append(entry.index)
                continue
            ui = entry.ui
            if revision(control, ui=ui) != entry.revision:
                broken.append(entry.index)
        if broken:
            raise BridgeError("ROLLBACK_INCOMPLETE", "A failed control write could not be fully undone.", status=500,
                              details={"entries": broken}) from exc
        raise BridgeError("CONTROL_BATCH_FAILED", "Writing failed; every change was rolled back.", status=409,
                          details={"rolled_back": True, "recovery": "rolled_back", "reason": type(exc).__name__}) from exc
    if (scene.frame_current, scene.frame_subframe) != frame:
        scene.frame_set(frame[0], subframe=frame[1])
    bpy.context.view_layer.update()
    try:
        if not bpy.app.background:
            bpy.ops.ed.undo_push(message="Scene controls via MCP bridge")
    except (RuntimeError, AttributeError):
        pass
    return _readback(action, entries, outcomes, readers_before)


def _readback(action: str, entries: list[_Entry], outcomes: dict[int, dict[str, Any]],
              readers_before: dict[int, list[dict[str, Any]]]) -> dict[str, Any]:
    scan = Scan()
    budget = [MAX_EFFECT_PROBES]
    results, effects, totals = [], [], {"drivers": 0, "changed": 0, "by_type": {}}
    for entry in entries:
        c = entry.control
        control = scan.controls[(c["id_type"], c["id_name"], c["path"])]
        after = _value(control)
        row: dict[str, Any] = {
            "index": entry.index, "control_id": control_id(c["id_type"], c["id_name"], c["path"]),
            "label": control["label"], "value_before": _round(entry.before), "value_after": _round(after),
            "revision": revision(control, ui=entry.ui), "animation": animation_state(control),
            **outcomes.get(entry.index, {}),
        }
        if control["kind"] == "node_group_value":
            row["users"] = {"count": len(control["users"]), "examples": control["users"][:5],
                            "note": "Shader results of node-group constants are not evaluated by the bridge; "
                                    "use blender_render_preview to see them."}
        before_rows = readers_before.get(entry.index, [])
        after_rows = _probe(control["readers"][: len(before_rows)], budget)
        for old, new in zip(before_rows, after_rows):
            totals["drivers"] += 1
            totals["by_type"][new["id_type"]] = totals["by_type"].get(new["id_type"], 0) + 1
            changed = old["value"] != new["value"]
            totals["changed"] += int(changed)
            if len(effects) < MAX_EFFECTS:
                effects.append({"control": entry.index, "id_type": new["id_type"], "id_name": new["id_name"],
                                "path": new["path"], "index": new["index"], "before": old["value"],
                                "after": new["value"]})
        row["readers"] = len(control["readers"])
        results.append(row)
    return {"action": action, "changed": len(results), "results": results, "effects": effects,
            "effects_total": totals, "effects_truncated": totals["drivers"] > len(effects)
            or any(len(e.control["readers"]) > len(readers_before.get(e.index, [])) for e in entries),
            "frame": _bpy().context.scene.frame_current}


STATUS = {"CONTROL_NOT_FOUND": 404, "CONTROL_TYPE_UNSUPPORTED": 400, "CONTROL_OUT_OF_RANGE": 400,
          "VALIDATION_ERROR": 400}


def _status(code: str) -> int:
    return STATUS.get(code, 409)


def scene_controls(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    action = args["action"]
    if action == "list":
        return _list(args)
    if action == "get":
        return _get(args)
    return _write(args)
