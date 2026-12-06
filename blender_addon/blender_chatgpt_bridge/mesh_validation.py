"""Bounded, explicit input contract for the experimental mesh tools."""
from __future__ import annotations

import re
from .protocol import BridgeError

# Local Blender-side bounds for one mesh (any source: created, edited, evaluated). Transport size is bounded
# separately by the request/response byte limits, which is what actually limits mesh data sent through MCP.
MAX_VERTICES = 2_097_152
MAX_EDGES = 6_291_456
MAX_FACES = 2_097_152
MAX_CORNERS = 8_388_608
MAX_PAGE = 4096
# Request-side caps for mesh data sent through the bridge (transport-bound), below the local bounds above.
MAX_CREATE_VERTICES = 262_144
MAX_CREATE_EDGES = 524_288
MAX_CREATE_FACES = 262_144
MAX_CREATE_CORNERS = 1_048_576
MAX_SELECTION = 262_144


def validate_mesh_args(operation, args):
    # Import lazily: validation.py dispatches these operations here.
    from .validation import _allowed, _name, _number, _int, _vec3

    def fail(message):
        raise BridgeError("VALIDATION_ERROR", message)

    def enum(value, choices, field):
        if not isinstance(value, str) or value not in choices:
            fail(f"Unsupported {field}.")
        return value

    def new_name(value):
        name = _name(value, "new_name")
        if len(name.encode("utf-8")) > 63:
            fail("New names must be at most 63 UTF-8 bytes.")
        return name

    def sequence(value, low, high, field):
        if not isinstance(value, list) or not low <= len(value) <= high:
            fail(f"Invalid {field} length.")
        return value

    def indices(value, low, high, maximum, field):
        result = [_int(i, field, 0, maximum) for i in sequence(value, low, high, field)]
        if len(set(result)) != len(result):
            fail(f"Duplicate index in {field}.")
        return result

    if operation == "get_mesh":
        _allowed(args, {"name", "domain", "offset", "limit"})
        return {"name": _name(args.get("name")), "domain": enum(args.get("domain", "vertices"), {"vertices", "edges", "faces"}, "domain"),
                "offset": _int(args.get("offset"), "offset", 0, MAX_EDGES, 0), "limit": _int(args.get("limit"), "limit", 1, MAX_PAGE, 128)}
    if operation == "create_mesh":
        _allowed(args, {"name", "vertices", "edges", "faces", "location", "shading"})
        vertices = [_vec3(v, "vertex") for v in sequence(args.get("vertices"), 1, MAX_CREATE_VERTICES, "vertices")]
        edges = [indices(e, 2, 2, len(vertices)-1, "edge") for e in sequence(args.get("edges", []), 0, MAX_CREATE_EDGES, "edges")]
        faces = [indices(f, 3, 64, len(vertices)-1, "face") for f in sequence(args.get("faces", []), 0, MAX_CREATE_FACES, "faces")]
        if len({tuple(sorted(e)) for e in edges}) != len(edges) or len({tuple(sorted(f)) for f in faces}) != len(faces):
            fail("Duplicate edge or face.")
        if sum(map(len, faces)) > MAX_CREATE_CORNERS:
            fail("Too many face corners.")
        return {"name": new_name(args.get("name")), "vertices": vertices, "edges": edges, "faces": faces,
                "location": _vec3(args.get("location"), "location", [0,0,0]), "shading": enum(args.get("shading", "flat"), {"flat","smooth"}, "shading")}
    # All changes create an explicitly named new object, never edit source data.
    base = {"name", "new_name", "expected_revision"}
    rev = args.get("expected_revision")
    if not isinstance(rev, str) or not re.fullmatch(r"[0-9a-f]{64}", rev):
        fail("expected_revision must be a SHA-256 hex fingerprint.")
    result = {"name": _name(args.get("name")), "new_name": new_name(args.get("new_name")), "expected_revision": rev}
    if result["name"] == result["new_name"]:
        fail("new_name must differ from source name.")
    if operation == "set_shading":
        _allowed(args, base | {"mode"})
        return {**result, "mode": enum(args.get("mode"), {"flat", "smooth"}, "mode")}
    if operation != "edit_mesh":
        fail("Unknown mesh operation.")
    op = enum(args.get("operation"), {"translate", "bevel", "subdivide", "extrude", "inset", "smooth", "recalculate_normals", "bisect"}, "operation")
    fields = {"translate": {"delta"}, "bevel": {"offset", "segments"}, "subdivide": {"cuts"}, "extrude": {"delta"}, "inset": {"thickness"}, "smooth": {"factor", "iterations"}, "recalculate_normals": set(), "bisect": {"plane_point", "plane_normal"}}[op]
    _allowed(args, base | {"operation", "selection"} | fields)
    result["operation"] = op
    if op not in {"bisect", "recalculate_normals"}:
        selection = args.get("selection")
        if not isinstance(selection, dict): fail("Explicit selection required.")
        _allowed(selection, {"mode", "indices"})
        mode = enum(selection.get("mode"), {"all", "indices"}, "selection mode")
        if mode == "all":
            _allowed(selection, {"mode"})
            result["selection"] = {"mode": "all"}
        else:
            result["selection"] = {"mode": "indices", "indices": indices(selection.get("indices"), 1, MAX_SELECTION, MAX_EDGES-1, "selection")}
    elif "selection" in args:
        fail("This operation applies to the whole mesh; selection not supported.")
    if op in {"translate", "extrude"}:
        result["delta"] = _vec3(args.get("delta"), "delta")
        if not any(result["delta"]): fail("delta must be nonzero.")
    elif op == "bevel":
        result.update(offset=_number(args.get("offset"), "offset", 0.000001, 100), segments=_int(args.get("segments"), "segments", 1, 4, 1))
    elif op == "subdivide":
        result["cuts"] = _int(args.get("cuts"), "cuts", 1, 4, 1)
    elif op == "inset":
        result["thickness"] = _number(args.get("thickness"), "thickness", 0.000001, 100)
    elif op == "smooth":
        result.update(factor=_number(args.get("factor"), "factor", 0.01, 1, 0.5), iterations=_int(args.get("iterations"), "iterations", 1, 5, 1))
    elif op == "bisect":
        result["plane_point"] = _vec3(args.get("plane_point"), "plane_point")
        result["plane_normal"] = _vec3(args.get("plane_normal"), "plane_normal")
        if not any(result["plane_normal"]): fail("plane_normal must be nonzero.")
    return result
