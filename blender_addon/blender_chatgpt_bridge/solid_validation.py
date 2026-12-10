"""Strict parameters for the H8 solid generator."""
from .protocol import BridgeError
from .selection_validation import _enum, _object, _pattern
from .validation import _allowed, _bool, _int, _name, _number, _vec3


_FIELDS = {
    "extrude_outline": {"outline", "holes", "hole_pattern", "height", "max_chord_error"},
    "revolve": {"profile", "segments", "close_profile", "caps", "radial_modulation"},
    "rounded_box": {"size", "radius", "segments", "wall_thickness"}
}
_BASE = {"name", "kind", "location", "shading", "operation_id", "expected_session_id"}


def _fail(message):
    raise BridgeError("VALIDATION_ERROR", message)


def _array(value, minimum, maximum):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        _fail("Invalid solid array length.")
    return value


def _point(value, low=-1_000_000, high=1_000_000):
    return [_number(v, "point", low, high) for v in _array(value, 2, 2)]


def _outline(value):
    result = []
    for row in _array(value, 3, 256):
        row = _object(row)
        _allowed(row, {"point", "arc_deg"})
        result.append({"point": _point(row.get("point")), "arc_deg": _number(row.get("arc_deg"), "arc_deg", -179, 179, 0)})
    return result


def validate_solid(value):
    value = _object(value)
    _allowed(value, (_BASE - {"kind"}) | {"solid"})
    solid = _object(value.get("solid"))
    kind = _enum(solid.get("kind"), "kind", _FIELDS.keys())
    _allowed(solid, {"kind"} | _FIELDS[kind])
    value = {**{key: item for key, item in value.items() if key != "solid"}, **solid}
    name = _name(value.get("name"))
    if len(name.encode("utf-8")) > 63:
        _fail("New object name exceeds 63 UTF-8 bytes.")
    result = dict(name=name, kind=kind, location=_vec3(value.get("location"), "location", [0, 0, 0]),
                  shading=_enum(value.get("shading", "flat"), "shading", {"flat", "smooth"}),
                  operation_id=_pattern(value.get("operation_id"), r"[A-Za-z0-9_-]{1,64}", "Invalid operation ID."),
                  expected_session_id=_pattern(value.get("expected_session_id"),
                    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", "Invalid session ID."))
    if kind == "extrude_outline":
        result.update(outline=_outline(value.get("outline")),
                      holes=[_outline(row) for row in _array(value.get("holes", []), 0, 16)],
                      height=_number(value.get("height"), "height", 1e-5, 1_000_000),
                      max_chord_error=_number(value.get("max_chord_error"), "max_chord_error", 1e-5, 1, 0.001))
        if "hole_pattern" in value:
            p = _object(value["hole_pattern"])
            _allowed(p, {"origin", "spacing", "rows", "columns", "radius", "segments"})
            result["hole_pattern"] = dict(origin=_point(p.get("origin")), spacing=_point(p.get("spacing"), 1e-5),
                rows=_int(p.get("rows"), "rows", 1, 8), columns=_int(p.get("columns"), "columns", 1, 8),
                radius=_number(p.get("radius"), "radius", 1e-5, 1_000_000),
                segments=_int(p.get("segments"), "segments", 8, 64, 24))
    elif kind == "revolve":
        profile = [_point(row) for row in _array(value.get("profile"), 2, 256)]
        if any(radius < 0 for radius, _ in profile):
            _fail("Revolution radius must be nonnegative.")
        closed = _bool(value.get("close_profile"), False)
        result.update(profile=profile, segments=_int(value.get("segments"), "segments", 8, 256, 64),
                      close_profile=closed, caps=_bool(value.get("caps"), not closed))
        if closed and result["caps"]:
            _fail("A closed revolution profile does not take end caps.")
        if "radial_modulation" in value:
            p = _object(value["radial_modulation"])
            _allowed(p, {"amplitude", "cycles", "phase_deg"})
            result["radial_modulation"] = dict(amplitude=_number(p.get("amplitude"), "amplitude", 0, 0.9),
                cycles=_int(p.get("cycles"), "cycles", 1, max(1, result["segments"] // 8)),
                phase_deg=_number(p.get("phase_deg"), "phase_deg", -360, 360, 0))
    else:
        size = _vec3(value.get("size"), "size")
        if min(size) < 1e-5:
            _fail("Rounded-box dimensions must be positive.")
        result.update(size=size, radius=_number(value.get("radius"), "radius", 0, 500_000, 0),
                      segments=_int(value.get("segments"), "segments", 1, 32, 6))
        if "wall_thickness" in value:
            result["wall_thickness"] = _number(value["wall_thickness"], "wall_thickness", 1e-5, 500_000)
    fields = _FIELDS[kind] | {"kind"}
    return {**{key: value for key, value in result.items() if key not in fields},
            "solid": {key: value for key, value in result.items() if key in fields}}
