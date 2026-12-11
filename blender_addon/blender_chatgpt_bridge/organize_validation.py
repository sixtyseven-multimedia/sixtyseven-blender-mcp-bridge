"""Strict parameters for journaled scene organization."""
from .protocol import BridgeError
from .selection_validation import _enum, _object, _pattern, validate_revision
from .validation import _allowed, _bool, _name, _vec3


_FIELDS = {
    "join": {"sources", "new_name", "retire_source"},
    "set_parent": {"object", "parent"},
    "clear_parent": {"object"},
    "create_collection": {"name", "parent_collection"},
    "move_collection": {"object", "collection"},
    "link_collection": {"object", "collection"},
    "instance": {"name", "collection", "location"},
    "delete_empty_collection": {"collection"}
}


def _ref(value):
    value = _object(value)
    _allowed(value, {"name", "expected_object_revision"})
    return {"name": _name(value.get("name")), "expected_object_revision": validate_revision(value.get("expected_object_revision"))}


def _new_name(name):
    name = _name(name)
    if len(name.encode("utf-8")) > 63:
        raise BridgeError("VALIDATION_ERROR", "New name exceeds 63 UTF-8 bytes.")
    return name


def validate_organization(value):
    value = _object(value)
    _allowed(value, {"action", "operation_id", "expected_session_id"})
    action = _object(value.get("action"))
    kind = _enum(action.get("type"), "type", _FIELDS.keys())
    _allowed(action, {"type"} | _FIELDS[kind])
    out = {"type": kind}
    if "object" in _FIELDS[kind]:
        out["object"] = _ref(action.get("object"))
    if "parent" in _FIELDS[kind]:
        out["parent"] = _ref(action.get("parent"))
    if "collection" in _FIELDS[kind]:
        out["collection"] = _name(action.get("collection"))
    if "name" in _FIELDS[kind]:
        out["name"] = _new_name(action.get("name"))
    if "parent_collection" in action:
        out["parent_collection"] = _name(action["parent_collection"])
    if kind == "instance":
        out["location"] = _vec3(action.get("location"), "location", [0, 0, 0])
    if kind == "join":
        sources = action.get("sources")
        if not isinstance(sources, list) or not 2 <= len(sources) <= 16:
            raise BridgeError("VALIDATION_ERROR", "Join requires two to sixteen sources.")
        out["sources"] = [_ref(src) for src in sources]
        if len({src["name"] for src in out["sources"]}) != len(out["sources"]):
            raise BridgeError("VALIDATION_ERROR", "Join source names must be distinct.")
        out["retire_source"] = _bool(action.get("retire_source"), False)
        if "new_name" in action:
            out["new_name"] = _new_name(action["new_name"])
    return {
        "action": out,
        "operation_id": _pattern(value.get("operation_id"), r"[A-Za-z0-9_-]{1,64}", "Invalid operation ID."),
        "expected_session_id": _pattern(value.get("expected_session_id"),
                    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", "Invalid session ID.")
    }
