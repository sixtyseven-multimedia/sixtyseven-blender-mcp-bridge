"""Strict, typed configuration for the H8 sweep generator."""
from .protocol import BridgeError
from .selection_validation import _enum, _object, _pattern
from .solid_validation import _array, _outline, _point
from .validation import _allowed, _bool, _name, _number, _vec3


def validate_sweep(args):
    args = _object(args)
    _allowed(args, {"name", "path", "profile", "max_chord_error", "closed", "caps", "join", "round_radius",
                    "miter_limit", "stations", "up", "location", "shading", "operation_id", "expected_session_id"})
    name = _name(args.get("name"))
    if len(name.encode("utf-8")) > 63:
        raise BridgeError("VALIDATION_ERROR", "Sweep name exceeds 63 UTF-8 bytes.")
    path = _object(args.get("path"))
    kind = _enum(path.get("kind"), "kind", {"points", "curve_object", "helix"})
    if kind == "points":
        _allowed(path, {"kind", "points"})
        path = dict(kind=kind, points=[_vec3(point, "point") for point in _array(path.get("points"), 2, 2048)])
    elif kind == "curve_object":
        _allowed(path, {"kind", "name"})
        path = dict(kind=kind, name=_name(path.get("name")))
    else:
        _allowed(path, {"kind", "radius", "pitch", "turns"})
        path = dict(kind=kind, radius=_number(path.get("radius"), "radius", 1e-5, 1_000_000),
                    pitch=_number(path.get("pitch"), "pitch", -1_000_000, 1_000_000),
                    turns=_number(path.get("turns"), "turns", 0.001, 100))
    profile = _object(args.get("profile"))
    kind = _enum(profile.get("kind"), "kind", {"circle", "rounded_rect", "polygon", "curve_object"})
    if kind == "circle":
        _allowed(profile, {"kind", "radius"})
        profile = dict(kind=kind, radius=_number(profile.get("radius"), "radius", 1e-5, 1_000_000))
    elif kind == "rounded_rect":
        _allowed(profile, {"kind", "size", "radius"})
        profile = dict(kind=kind, size=_point(profile.get("size"), 1e-5),
                       radius=_number(profile.get("radius"), "radius", 0, 1_000_000, 0))
    elif kind == "polygon":
        _allowed(profile, {"kind", "outline", "holes"})
        profile = dict(kind=kind, outline=_outline(profile.get("outline")),
                       holes=[_outline(row) for row in _array(profile.get("holes", []), 0, 16)])
    else:
        _allowed(profile, {"kind", "name"})
        profile = dict(kind=kind, name=_name(profile.get("name")))
    closed = _bool(args.get("closed"), False)
    caps = _bool(args.get("caps"), not closed)
    if closed and caps:
        raise BridgeError("VALIDATION_ERROR", "A closed path does not take end caps.")
    stations = []
    for row in _array(args.get("stations", [{"at": 0}]), 1, 16):
        row = _object(row)
        _allowed(row, {"at", "scale", "twist_deg"})
        stations.append(dict(at=_number(row.get("at"), "at", 0, 1),
                             scale=_number(row.get("scale"), "scale", 0.0001, 100, 1),
                             twist_deg=_number(row.get("twist_deg"), "twist_deg", -3600, 3600, 0)))
    if any(right["at"] <= left["at"] for left, right in zip(stations, stations[1:])):
        raise BridgeError("VALIDATION_ERROR", "Sweep stations must follow increasing path position.")
    result = dict(name=name, path=path, profile=profile, closed=closed, caps=caps, stations=stations,
                  max_chord_error=_number(args.get("max_chord_error"), "max_chord_error", 1e-5, 1, 0.001),
                  join=_enum(args.get("join", "miter"), "join", {"miter", "round"}),
                  miter_limit=_number(args.get("miter_limit"), "miter_limit", 1, 10, 4),
                  location=_vec3(args.get("location"), "location", [0, 0, 0]),
                  shading=_enum(args.get("shading", "smooth"), "shading", {"flat", "smooth"}),
                  operation_id=_pattern(args.get("operation_id"), r"[A-Za-z0-9_-]{1,64}", "Invalid operation ID."),
                  expected_session_id=_pattern(args.get("expected_session_id"),
                    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", "Invalid session ID."))
    if result["join"] == "round":
        result["round_radius"] = _number(args.get("round_radius"), "round_radius", 1e-5, 1_000_000)
    elif "round_radius" in args:
        raise BridgeError("VALIDATION_ERROR", "round_radius is available only for round joins.")
    if "up" in args:
        result["up"] = _vec3(args["up"], "up")
    return result
