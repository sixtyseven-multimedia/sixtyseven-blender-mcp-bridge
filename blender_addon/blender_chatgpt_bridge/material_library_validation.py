"""Material library wire argument checks."""
from uuid import UUID

from .graph_validation import choice, OPERATION_ID, REVISION, invalid, record, string
from .material_definition import KEY
from .validation import _int

ACTIONS = {
    "list": ((), ("offset", "limit")),
    "get": (("definition_name",), ()),
    "validate": ((), ("definition_name", "definition", "params")),
    "save": ((), ("material_name", "definition_name", "definition", "operation_id", "expected_session_id")),
    "instantiate": (("material_name", "operation_id", "expected_session_id"),
                    ("definition_name", "definition", "params", "if_exists", "expected_revision")),
    "export": (("material_name",), ("definition_name",)),
}


def validate_material_library(args):
    action = args.get("action") if isinstance(args, dict) else None
    if not isinstance(action, str) or action not in ACTIONS:
        invalid("Unknown material library action.")
    required, optional = ACTIONS[action]
    record(args, ("action", *required), optional)
    if "definition_name" in args and (not isinstance(args["definition_name"], str)
                                      or not KEY.fullmatch(args["definition_name"])):
        invalid("Invalid material definition key.")
    if "material_name" in args:
        string(args["material_name"])
    for field, cap in (("definition", 262144), ("params", 16384)):
        if field in args:
            value = args[field]
            if not isinstance(value, str) or not 2 <= len(value.encode("utf-16-le")) // 2 <= cap:
                invalid("Supply a bounded JSON text argument.")
    if action in {"validate", "instantiate"} and ("definition" in args) == ("definition_name" in args):
        invalid("Specify either an inline definition or a definition key.")
    if action == "save" and (("definition" in args) == ("material_name" in args)
                             or "definition" in args and "definition_name" in args):
        invalid("Specify one inline definition or one material to save.")
    if "if_exists" in args:
        choice(args["if_exists"], "if_exists", {"error", "update", "reuse"})
    if "expected_revision" in args and (not isinstance(args["expected_revision"], str)
                                        or not REVISION.fullmatch(args["expected_revision"])):
        invalid("Expected a g2 material revision.")
    for field, lo, hi in (("offset", 0, 100000), ("limit", 1, 64)):
        if field in args:
            _int(args[field], field, lo, hi)
    if action in {"instantiate", "save"}:
        op = args.get("operation_id")
        session = args.get("expected_session_id")
        if not isinstance(op, str) or not OPERATION_ID.fullmatch(op):
            invalid("Invalid operation ID.")
        try:
            if not isinstance(session, str) or str(UUID(session)) != session:
                invalid("Invalid session ID.")
        except ValueError:
            invalid("Invalid session ID.")
    return dict(args)
