"""Strict action-dependent arguments for manage_uv."""
import re
from uuid import UUID

from .graph_validation import choice, OPERATION_ID, invalid, record, string
from .material_slots_validation import check_digest
from .validation import _bool, _number, _int

FACE = ("face_tag", "expected_tag_revision")
ACTIONS = {
    "list_layers": ((), ()),
    "analyze": ((), ("layer", "texture_size")),
    "add_layer": (("layer",), ("copy_active",)),
    "remove_layer": (("layer",), ()),
    "rename_layer": (("layer", "new_name"), ()),
    "set_active": (("layer",), ()),
    "set_render_active": (("layer",), ()),
    "project": ((), ("layer", "method", "axis", "scale", "rotation_degrees", "offset_uv", *FACE)),
    "unwrap": ((), ("layer", "method", "angle_limit", "margin", "use_seams", *FACE)),
    "mark_seams": ((), ("edge_indices", "angle_limit", "seam", *FACE)),
    "transform_islands": ((), ("layer", "scale", "rotation_degrees", "offset_uv", *FACE)),
    "pack_islands": ((), ("layer", "margin", "rotate", *FACE)),
    "normalize_density": ((), ("layer", *FACE)),
}
READ = {"list_layers", "analyze"}
BINDING = ("expected_mesh_revision", "operation_id", "expected_session_id")
PROJECTIONS = {"box", "cylinder", "sphere", "planar"}
UNWRAP = {"angle_based", "conformal", "smart_project"}


def validate_uv(args):
    action = args.get("action") if isinstance(args, dict) else None
    if not isinstance(action, str) or action not in ACTIONS:
        invalid("Unknown UV action.")
    required, optional = ACTIONS[action]
    if action not in READ:
        required += BINDING
        optional += ("allow_shared",)
    record(args, ("action", "object_name", *required), optional)
    for field in ("object_name", "layer", "new_name"):
        if field in args:
            string(args[field])
    for field in ("expected_mesh_revision", "expected_tag_revision"):
        if field in args:
            check_digest(args[field])
    if ("face_tag" in args) != ("expected_tag_revision" in args):
        invalid("A face tag and its revision must be supplied together.")
    if "face_tag" in args and (not isinstance(args["face_tag"], str)
                               or not re.fullmatch(r"[a-z0-9_]{1,32}", args["face_tag"])):
        invalid("Invalid face tag name.")
    if "method" in args:
        choice(args["method"], "method", PROJECTIONS if action == "project" else UNWRAP)
    if "axis" in args:
        choice(args["axis"], "axis", {"x", "y", "z"})
    for field in ("allow_shared", "copy_active", "use_seams", "seam", "rotate"):
        if field in args:
            _bool(args[field])
    for field, lo, hi in (("angle_limit", 0, 180), ("rotation_degrees", -360, 360), ("margin", 0, 0.25)):
        if field in args:
            _number(args[field], field, lo, hi)
    for field, lo in (("scale", 0.001), ("offset_uv", -1024)):
        if field in args:
            pair = args[field]
            if not isinstance(pair, list) or len(pair) != 2:
                invalid("Expected two UV coordinates.")
            for value in pair:
                _number(value, field, lo, 1024)
    if "texture_size" in args:
        _int(args["texture_size"], "texture_size", 1, 16384)
    if "edge_indices" in args:
        indices = args["edge_indices"]
        if not isinstance(indices, list) or not 1 <= len(indices) <= 4096 or "face_tag" in args or "angle_limit" in args:
            invalid("Supply explicit edges or a tag/angle criterion.")
        for index in indices:
            _int(index, "edge_indices", 0, 499999)
    if action not in READ:
        op = args["operation_id"]
        session = args["expected_session_id"]
        if not isinstance(op, str) or not OPERATION_ID.fullmatch(op):
            invalid("Invalid operation ID.")
        try:
            if not isinstance(session, str) or str(UUID(session)) != session:
                invalid("Invalid session ID.")
        except ValueError:
            invalid("Invalid session ID.")
    return dict(args)
