"""Validate modifier plan and its version/session envelope."""
from .selection_validation import _enum, _object, _pattern, validate_revision
from .validation import _add_modifier, _allowed, _bool, _int, _name
from .protocol import BridgeError

_ACTIONS = {"move": {"modifier_name", "index"}, "enable": {"modifier_name", "enabled"},
            "remove": {"modifier_name"}, "replace": {"modifier_name", "definition"},
            "apply": {"through_modifier"}}


def _invalid(message):
    raise BridgeError("VALIDATION_ERROR", message)


def validate_manage(args):
    value = _object(args)
    _allowed(value, {"name", "actions", "expected_object_revision", "expected_mesh_revision", "new_name",
                    "operation_id", "expected_session_id", "retire_source"})
    actions = value.get("actions")
    if not isinstance(actions, list) or not 1 <= len(actions) <= 16:
        _invalid("Provide one to sixteen modifier actions.")
    result = {"name": _name(value.get("name")), "expected_object_revision": validate_revision(value.get("expected_object_revision")),
              "operation_id": _pattern(value.get("operation_id"), r"[A-Za-z0-9_-]{1,64}", "Invalid operation ID."),
              "expected_session_id": _pattern(value.get("expected_session_id"),
                  r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", "Invalid session ID.")}
    checked = []
    for raw in actions:
        action = _object(raw)
        kind = _enum(action.get("type"), "type", _ACTIONS)
        _allowed(action, {"type"} | _ACTIONS[kind])
        target_field = "through_modifier" if kind == "apply" else "modifier_name"
        row = {"type": kind, target_field: _name(action.get(target_field), target_field)}
        if kind == "move":
            row["index"] = _int(action.get("index"), "index", 0, 15)
        elif kind == "enable":
            row["enabled"] = _bool(action.get("enabled"))
        elif kind == "replace":
            definition = _object(action.get("definition"))
            if {"object_name", "modifier_name"} & definition.keys():
                _invalid("Replacement defines modifier parameters only.")
            validated = _add_modifier({**definition, "object_name": "Replacement"})
            validated.pop("object_name")
            row["definition"] = validated
        checked.append(row)
    apply_count = sum(action["type"] == "apply" for action in checked)
    if apply_count > 1:
        _invalid("Apply a prefix at most once per call.")
    if ("expected_mesh_revision" in value) != bool(apply_count):
        _invalid("Only apply requires expected_mesh_revision.")
    result["retire_source"] = _bool(value.get("retire_source"), False)
    if result["retire_source"] and not apply_count:
        _invalid("retire_source requires an apply action.")
    if "new_name" in value and not apply_count:
        _invalid("new_name requires an apply action.")
    if apply_count:
        result["expected_mesh_revision"] = validate_revision(value["expected_mesh_revision"])
        if "new_name" in value:
            result["new_name"] = _name(value["new_name"])
    result["actions"] = checked
    return result
