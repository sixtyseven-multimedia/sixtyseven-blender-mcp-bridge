"""Validate bounded H8 deformation actions independently of Blender."""
from .selection_validation import _enum, _object, _pattern, validate_revision, validate_selection
from .validation import _allowed, _bool, _name, _number, _vec3
from .protocol import BridgeError
from .modeling_session import FIELDS as BINDING_FIELDS, validate_binding

STEP_ID = r"[A-Za-z0-9_-]{1,32}"
FIELDS = {
    "translate": {"delta"}, "rotate": {"axis", "angle_deg"}, "scale": {"factor"},
    "shrink_fatten": {"distance"}, "slide": {"axis", "factor"}, "smooth": {"strength"},
    "relax": {"strength"}, "circularize": {"axis", "radius"}, "flatten": {"axis"},
    "space_evenly": set(), "snap_to": {"axis", "spacing"},
}
FALLOFF = {"translate", "rotate", "scale", "shrink_fatten", "smooth"}
REVISIONS = {"expected_mesh_revision", "expected_tag_revision", "expected_object_revision",
             "expected_selection_digest"}


def _fail(message):
    raise BridgeError("VALIDATION_ERROR", message)


def _falloff(args):
    value = _object(args)
    _allowed(value, {"center", "radius", "curve", "connected_only"})
    return {
        "center": _vec3(value.get("center"), "center"),
        "radius": _number(value.get("radius"), "radius", 0.000001, 1_000_000),
        "curve": _enum(value.get("curve", "smooth"), "curve", {"linear", "smooth", "constant"}),
        "connected_only": _bool(value.get("connected_only"), False),
    }


def _step(args):
    value = _object(args)
    kind = _enum(value.get("type"), "type", set(FIELDS))
    fields = FIELDS[kind]
    common = {"type", "step_id", "selection", "pivot", "pivot_point", "space"}
    _allowed(value, common | fields | ({"falloff"} if kind in FALLOFF else set()))
    selection = validate_selection(value.get("selection"))
    if selection["domain"] != "vertices":
        _fail("Deformation requires a vertex selection.")
    pivot = _enum(value.get("pivot", "selection_center"), "pivot",
                  {"origin", "selection_center", "bounds_center", "point"})
    if (pivot == "point") != ("pivot_point" in value):
        _fail("pivot_point is required only with the point pivot.")
    out = {"type": kind, "step_id": _pattern(value.get("step_id"), STEP_ID, "Invalid step ID."),
           "selection": selection, "pivot": pivot,
           "space": _enum(value.get("space", selection["space"]), "space", {"object", "world"})}
    for key in ("delta", "axis", "pivot_point"):
        if key in value or key in fields - {"radius", "spacing"}:
            out[key] = _vec3(value.get(key), key)
    if kind == "scale":
        out["factor"] = _vec3(value.get("factor"), "factor")
    limits = {"angle_deg": (-360, 360), "distance": (-10_000, 10_000), "factor": (-1, 1),
              "strength": (0, 1), "radius": (0.000001, 1_000_000), "spacing": (0.000001, 1_000_000)}
    for key in fields & limits.keys():
        if kind == "scale" and key == "factor" or key in {"radius", "spacing"} and key not in value:
            continue
        out[key] = _number(value.get(key), key, *limits[key])
    if "falloff" in value:
        out["falloff"] = _falloff(value["falloff"])
    return out


def validate_deform(args):
    value = _object(args)
    _allowed(value, {"name", "new_name", "steps", "retire_source"} | REVISIONS | BINDING_FIELDS)
    steps = value.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 16:
        _fail("Deformation requires one to sixteen steps.")
    checked = []
    step_ids = set()
    for raw in steps:
        step = _step(raw)
        for criterion in step["selection"]["criteria"]:
            if criterion["by"] == "role" and (criterion["step_id"] not in step_ids or criterion["role"] != "affected"):
                _fail("Deformation roles must reference affected vertices of an earlier step.")
        if step["step_id"] in step_ids:
            _fail("Step IDs must be unique.")
        step_ids.add(step["step_id"])
        checked.append(step)
    result = {"name": _name(value.get("name")), "steps": checked,
              "retire_source": _bool(value.get("retire_source"), False),
              "expected_mesh_revision": validate_revision(value.get("expected_mesh_revision"))}
    for key in REVISIONS - {"expected_mesh_revision"}:
        if key in value:
            result[key] = validate_revision(value[key])
    if "new_name" in value:
        result["new_name"] = _name(value["new_name"])
    return {**result, **validate_binding(value)}
