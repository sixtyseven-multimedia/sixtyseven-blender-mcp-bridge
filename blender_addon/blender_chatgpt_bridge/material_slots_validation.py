"""Validate the material slot action and its revision dependencies."""
import re
from uuid import UUID

from .graph_validation import choice, OPERATION_ID, invalid, record, string
from .validation import _bool, _int

ACTIONS = {
    "list": (("object_name",), ()),
    "add_slot": (("object_name", "expected_slots_revision"), ("material_name",)),
    "remove_slot": (("object_name", "expected_slots_revision", "slot_index"), ("replacement_index",)),
    "move_slot": (("object_name", "expected_slots_revision", "slot_index", "to_index"), ()),
    "set_link": (("object_name", "expected_slots_revision", "slot_index", "link"), ()),
    "assign": (("object_name", "expected_slots_revision", "slot_index", "material_name"), ()),
    "assign_faces": (("object_name", "expected_slots_revision", "slot_index", "face_tag",
                      "expected_mesh_revision", "expected_tag_revision"), ()),
    "remap": (("material_name", "replacement_material_name", "targets"), ()),
    "copy_from": (("source_name", "expected_slots_revision", "targets"), ()),
}


def validate_material_slots(args):
    action = args.get("action") if isinstance(args, dict) else None
    if not isinstance(action, str) or action not in ACTIONS:
        invalid("Unknown material slots action.")
    required, optional = ACTIONS[action]
    if action != "list":
        required += ("operation_id", "expected_session_id")
        optional += ("allow_shared",)
        if action in {"remove_slot", "move_slot"}:
            optional += ("expected_mesh_revision",)
    record(args, ("action", *required), optional)
    for field in ("object_name", "material_name", "replacement_material_name", "source_name"):
        if field in args:
            string(args[field])
    for field in ("slot_index", "replacement_index", "to_index"):
        if field in args:
            _int(args[field], field, 0, 32766)
    for field in ("expected_slots_revision", "expected_mesh_revision", "expected_tag_revision"):
        if field in args:
            check_digest(args[field])
    if "face_tag" in args and (not isinstance(args["face_tag"], str)
                               or not re.fullmatch(r"[a-z0-9_]{1,32}", args["face_tag"])):
        invalid("Invalid face tag name.")
    if "link" in args:
        choice(args["link"], "link", {"DATA", "OBJECT"})
    if "allow_shared" in args:
        _bool(args["allow_shared"])
    if "targets" in args:
        targets = args["targets"]
        if not isinstance(targets, list) or not 1 <= len(targets) <= 64:
            invalid("Supply between one and 64 targets.")
        seen = set()
        for target in targets:
            record(target, ("object_name", "expected_slots_revision"),
                   ("expected_mesh_revision",) if action == "copy_from" else ())
            string(target["object_name"])
            check_digest(target["expected_slots_revision"])
            if "expected_mesh_revision" in target:
                check_digest(target["expected_mesh_revision"])
            if target["object_name"] in seen:
                invalid("Duplicate slot target.")
            seen.add(target["object_name"])
    if action != "list":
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


def check_digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        invalid("Invalid revision digest.")
