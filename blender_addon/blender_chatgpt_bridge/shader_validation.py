"""Validation for read-only shader capability operations."""

from .validation import _allowed, _bool, _name, _int

OPS = {
    "list_shader_capabilities",
    "get_shader_capabilities",
}


def validate_shader_args(operation, args):
    keys = {"offset", "limit"}

    if operation == "get_shader_capabilities":
        keys.update({"material_name", "node_name", "include_authoring"})

    _allowed(args, keys)

    result = {
        "offset": _int(
            args.get("offset", 0), "offset", 0, 100000
        ),
        "limit": _int(
            args.get("limit", 8), "limit", 1, 16
        ),
    }

    if operation == "get_shader_capabilities":
        result["material_name"] = _name(
            args.get("material_name"), "material_name"
        )
        result["node_name"] = _name(
            args.get("node_name"), "node_name"
        )
        if "include_authoring" in args:
            result["include_authoring"] = _bool(args["include_authoring"])

    return result
