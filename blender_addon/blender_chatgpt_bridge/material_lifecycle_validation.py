"""Material lifecycle validation, shared by envelope and direct dispatch."""
from __future__ import annotations

from uuid import UUID

from .graph_validation import choice, OPERATION_ID, REVISION, invalid, record, string
from .validation import _bool, _color, _int

ACTIONS = {
    "create_empty": (("material_name",), ("template",)),
    "duplicate": (("source_name", "new_name", "expected_revision"), ("deep",)),
    "rename": (("material_name", "new_name", "expected_revision"), ()),
    "delete": (("material_name", "expected_revision"), ("dry_run",)),
    "set_settings": (("material_name", "expected_revision", "settings"), ()),
    "set_fake_user": (("material_name", "expected_revision", "fake_user"), ()),
    "purge_unused": ((), ("dry_run", "targets", "limit")),
}
SETTINGS = {
    "surface_render_method": {"DITHERED", "BLENDED"},
    "displacement_method": {"BUMP", "DISPLACEMENT", "BOTH"},
    "thickness_mode": {"SPHERE", "SLAB"},
}
FLAGS = {"use_backface_culling", "use_backface_culling_shadow", "use_transparent_shadow"}


def validate_settings(args):
    record(args, (), SETTINGS.keys() | FLAGS | {"pass_index", "viewport_color"})
    if not args:
        invalid("Specify at least one material setting.")
    normalized = {}
    for key, value in args.items():
        if key in SETTINGS:
            normalized[key] = choice(value, key, SETTINGS[key])
        elif key in FLAGS:
            normalized[key] = _bool(value)
        elif key == "pass_index":
            normalized[key] = _int(value, key, 0, 32767)
        else:
            normalized[key] = _color(value, key, 4)
    return normalized


def revision(value):
    if not isinstance(value, str) or not REVISION.fullmatch(value):
        invalid("Supply a g2 material revision.")


def validate_material_lifecycle(args):
    action = args.get("action") if isinstance(args, dict) else None
    if not isinstance(action, str) or action not in ACTIONS:
        invalid("Unknown material action.")
    required, optional = ACTIONS[action]
    record(args, ("action", *required), (*optional, "operation_id", "expected_session_id"))
    result = dict(args)
    for name in ("material_name","source_name","new_name"):
        if name in args:
            string(args[name])
    if "expected_revision" in args:
        revision(args["expected_revision"])
    if "template" in args:
        result["template"] = choice(args["template"],"template",{"principled","empty"})
    for key in ("deep","dry_run","fake_user"):
        if key in args:
            result[key] = _bool(args[key])
    if "settings" in args:
        result["settings"] = validate_settings(args["settings"])
    dry = args.get("dry_run", action == "purge_unused")
    if action in {"delete","purge_unused"}:
        result["dry_run"] = dry
    if action == "purge_unused":
        result["limit"] = _int(args.get("limit", 16), "limit", 1, 32)
        targets = args.get("targets", [])
        if not isinstance(targets, list) or len(targets) > result["limit"] or (not dry and not targets):
            invalid("Purging requires an explicit bounded set of targets.")
        seen = set()
        for target in targets:
            record(target, ("material_name", "expected_revision"))
            string(target["material_name"])
            revision(target["expected_revision"])
            if target["material_name"] in seen:
                invalid("Duplicate purge target.")
            seen.add(target["material_name"])
    replay = (action not in {"create_empty","purge_unused"} and not dry) or (action == "purge_unused" and not dry)
    if replay or "operation_id" in args or "expected_session_id" in args:
        operation = args.get("operation_id")
        session = args.get("expected_session_id")
        if not isinstance(operation, str) or not OPERATION_ID.fullmatch(operation):
            invalid("Supply an operation ID and a session ID together.")
        try:
            if not isinstance(session, str) or str(UUID(session)) != session:
                invalid("Invalid session ID.")
        except ValueError:
            invalid("Invalid session ID.")
    return result
