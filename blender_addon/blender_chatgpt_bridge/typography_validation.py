"""Validation for the additive typography tools."""
import unicodedata

from .protocol import BridgeError
from .validation import _allowed, _bool, _int, _name, _number, _vec3


def choice(value, options):
    if not isinstance(value, str) or value not in options:
        raise BridgeError("VALIDATION_ERROR", "Invalid typography option.", status=400)
    return value


def validate(operation, args):
    common = {"name", "resolution", "extrude", "bevel_depth", "bevel_resolution", "location"}
    fields = ({"text", "font", "size", "fit_width", "align_x", "align_y", "character_spacing",
               "word_spacing", "line_spacing", "shear", "result"} if operation == "create_text"
              else {"path", "target_width", "units", "dpi", "mode", "join"})
    _allowed(args, common | fields)
    if any(value is None for value in args.values()):
        raise BridgeError("VALIDATION_ERROR", "Typography fields cannot be null.", status=400)
    result = dict(name=_name(args.get("name")), resolution=_int(args.get("resolution", 8), "resolution", 1, 16),
                  extrude=_number(args.get("extrude", 0), "extrude", 0, 1),
                  bevel_depth=_number(args.get("bevel_depth", 0), "bevel_depth", 0, .5),
                  bevel_resolution=_int(args.get("bevel_resolution", 2), "bevel_resolution", 0, 6),
                  location=_vec3(args.get("location"), "location", [0, 0, 0]))
    try:
        name_bytes = len(result["name"].encode("utf-8"))
    except UnicodeError as error:
        raise BridgeError("VALIDATION_ERROR", "Object name is not valid UTF-8.", status=400) from error
    if name_bytes > 63 or result["bevel_depth"] > result["extrude"] / 2:
        raise BridgeError("VALIDATION_ERROR", "Name or bevel depth exceeds its limit.", status=400)
    if operation == "create_text":
        body = args.get("text")
        if not isinstance(body, str) or not body.strip() or any(not c.isprintable() for c in body):
            raise BridgeError("TEXT_INVALID", "Provide printable nonblank text.", status=400)
        body = unicodedata.normalize("NFC", body)
        if len(body) > 64:
            raise BridgeError("TEXT_TOO_LONG", "Text exceeds 64 characters.", status=400)
        font = args.get("font", "builtin")
        if not isinstance(font, str) or not 1 <= len(font) <= 512:
            raise BridgeError("FONT_UNSUPPORTED", "Provide builtin or a project font path.", status=400)
        result.update(text=body, font=font,
                      size=_number(args.get("size", 1), "size", .001, 10),
                      align_x=choice(args.get("align_x", "LEFT"), {"LEFT", "CENTER", "RIGHT"}),
                      align_y=choice(args.get("align_y", "BASELINE"), {"BASELINE", "TOP", "CENTER", "BOTTOM"}),
                      character_spacing=_number(args.get("character_spacing", 1), "character_spacing", .5, 3),
                      word_spacing=_number(args.get("word_spacing", 1), "word_spacing", .5, 3),
                      line_spacing=_number(args.get("line_spacing", 1), "line_spacing", .5, 3),
                      shear=_number(args.get("shear", 0), "shear", -1, 1),
                      result=choice(args.get("result", "mesh"), {"curve", "mesh"}))
        if "fit_width" in args:
            result["fit_width"] = _number(args["fit_width"], "fit_width", .001, 10)
    else:
        path = args.get("path")
        if not isinstance(path, str) or not 1 <= len(path) <= 512:
            raise BridgeError("VALIDATION_ERROR", "Provide a bounded SVG project path.", status=400)
        result.update(path=path, dpi=_number(args.get("dpi", 96), "dpi", 36, 600),
                      mode=choice(args.get("mode", "curves"), {"curves", "mesh"}),
                      join=_bool(args.get("join"), True))
        if "units" in args:
            result["units"] = choice(args["units"], {"mm", "cm", "m", "px"})
        if "target_width" in args:
            result["target_width"] = _number(args["target_width"], "target_width", .001, 10)
    return result
