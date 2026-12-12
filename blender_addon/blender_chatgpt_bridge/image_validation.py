"""Mirrors the flat image tool contract on the Blender wire."""
from .graph_validation import choice, invalid, record, string
from .validation import _bool, _color, _int
from .operations.images import COLORS

ALPHA = {"STRAIGHT", "PREMUL", "CHANNEL_PACKED", "NONE"}
ROLES = {"color", "data", "normal", "height", "mask", "hdri"}
KINDS = {"color", "uv_grid", "color_grid", "checker"}
ACTIONS = {
    "scan": ((), ("relative_path", "offset", "limit")),
    "list": ((), ("offset", "limit")),
    "get": (("image_name",), ()),
    "import_file": (("relative_path",), ("image_name", "role")),
    "create_generated": (("image_name", "width", "height"), ("kind", "color", "float")),
    "set_colorspace": (("image_name", "colorspace"), ()),
    "set_alpha_mode": (("image_name", "alpha_mode"), ()),
    "rename": (("image_name", "new_name"), ()),
    "pack": (("image_name",), ()),
    "remove": (("image_name",), ()),
}


def validate_images(args):
    action = args.get("action") if isinstance(args, dict) else None
    if not isinstance(action, str) or action not in ACTIONS:
        invalid("Unknown image action.")
    required, optional = ACTIONS[action]
    record(args, ("action", *required), optional)
    for name in ("image_name", "new_name"):
        if name in args:
            string(args[name])
    if "relative_path" in args:
        path = args["relative_path"]
        if not isinstance(path, str) or not 1 <= len(path) <= 512:
            invalid("Supply a bounded relative texture path.")
    for name, options in (("role", ROLES), ("kind", KINDS), ("colorspace", COLORS), ("alpha_mode", ALPHA)):
        if name in args:
            choice(args[name], name, options)
    for name, lower, upper in (("width", 1, 4096), ("height", 1, 4096), ("offset", 0, 256), ("limit", 1, 64)):
        if name in args:
            _int(args[name], name, lower, upper)
    if "float" in args:
        _bool(args["float"])
    if "color" in args:
        _color(args["color"], "color", 4)
        if args.get("kind", "color") != "color":
            invalid("Only a solid generated image accepts a color.")
    return dict(args)
