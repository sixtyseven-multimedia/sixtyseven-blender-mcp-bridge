"""Validate typed construction steps and the detached mesh write envelope."""
from .selection_validation import _enum, _object, _pattern, ROLE_NAMES, validate_revision, validate_selection, validate_tag
from .validation import _allowed, _bool, _int, _name, _number, _vec3
from .protocol import BridgeError
from .modeling_session import FIELDS as BINDING_FIELDS, validate_binding

OPERATIONS = {
    "extrude": ("faces", {"delta":"vector"}),
    "inset": ("faces", {"thickness":"positive","depth":"number"}),
    "loop_cut": ("edges", {"cuts":"cuts"}),
    "subdivide": ("edges", {"cuts":"cuts"}),
    "offset_loops": ("edges", {"thickness":"positive","outset":"bool"}),
    "bisect": ("faces", {"plane_point":"vector","plane_normal":"axis","tolerance":"tolerance","clear_outer":"bool","clear_inner":"bool"}),
    "spin": ("edges", {"center":"vector","axis":"axis","angle_deg":"angle","segments":"segments"}),
    "bridge": ("edges", {}),
    "fill": ("edges", {}),
    "grid_fill": ("edges", {}),
    "fill_holes": ("edges", {"max_sides":"sides"}),
    "duplicate": ("faces", {"delta":"vector"}),
    "mirror": ("faces", {"axis":"axis_name","origin":"number"}),
}
REVISION_FIELDS = ("expected_object_revision", "expected_tag_revision", "expected_selection_digest")


def _bad(message):
    raise BridgeError("VALIDATION_ERROR", message)


def _step(raw):
    value = _object(raw)
    kind = _enum(value.get("type"), "type", OPERATIONS)
    domain, fields = OPERATIONS[kind]
    _allowed(value, {"type", "step_id", "selection", "tag_result"} | fields.keys())
    selection = validate_selection(value.get("selection"))
    if selection["domain"] != domain:
        _bad(f"{kind} requires a {domain} selection.")
    if kind == "loop_cut" and not any(criterion["by"] in {"ring", "role"} for criterion in selection["criteria"]):
        _bad("Loop cut requires a ring selection or an earlier edge role.")
    out = {"type": kind, "selection": selection,
           "step_id": _pattern(value.get("step_id"), r"[A-Za-z0-9_-]{1,32}", "Invalid construction step ID.")}
    for name, field in fields.items():
        raw = value.get(name)
        if field in {"vector", "axis"}:
            out[name] = _vec3(raw, name, [0, 0, 0] if kind == "duplicate" and name == "delta" else None)
            if field == "axis" and (sum(x*x for x in out[name]) <= 1e-16):
                _bad("Axis or normal must be nonzero.")
        elif field in {"positive", "number", "angle", "tolerance"}:
            limits = {"positive": (1e-6, 100, None), "number": (-10_000, 10_000, 0),
                      "angle": (-360, 360, 360), "tolerance": (1e-8, 0.1, 1e-6)}
            out[name] = _number(raw, name, *limits[field])
            if field == "angle" and abs(out[name]) <= 1e-6:
                _bad("Spin requires a nonzero angle.")
        elif field == "bool":
            out[name] = _bool(raw, False)
        elif field == "axis_name":
            out[name] = _enum(raw, name, {"x", "y", "z"})
        else:
            limits = {"cuts": (1, 8, 1), "segments": (1, 64, 16), "sides": (0, 2048, 0)}
            out[name] = _int(raw, name, *limits[field])
    if "tag_result" in value:
        tags = value["tag_result"]
        if not isinstance(tags, list) or not 1 <= len(tags) <= 8:
            _bad("Provide one to eight tag bindings.")
        out["tag_result"] = []
        for raw in tags:
            item = _object(raw)
            _allowed(item, {"role", "tag"})
            out["tag_result"].append({"role": _enum(item.get("role"), "role", ROLE_NAMES),
                                      "tag": validate_tag(item.get("tag"))})
        if len({item["tag"] for item in out["tag_result"]}) != len(out["tag_result"]):
            _bad("Each resulting tag must be distinct.")
    if out.get("clear_outer") and out.get("clear_inner"):
        _bad("Choose at most one side to clear.")
    return out


def validate_construct(args):
    value = _object(args)
    _allowed(value, {"name", "new_name", "steps", "expected_mesh_revision", "retire_source", *REVISION_FIELDS} | BINDING_FIELDS)
    steps = value.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 16:
        _bad("Construction requires one to sixteen steps.")
    checked, seen = [], set()
    for raw in steps:
        step = _step(raw)
        for criterion in step["selection"]["criteria"]:
            if criterion["by"] == "role" and criterion["step_id"] not in seen:
                _bad("Roles must reference an earlier construction step.")
        if step["step_id"] in seen:
            _bad("Step IDs must be unique.")
        seen.add(step["step_id"])
        checked.append(step)
    result = {"name": _name(value.get("name")), "steps": checked,
              "expected_mesh_revision": validate_revision(value.get("expected_mesh_revision")),
              "retire_source": _bool(value.get("retire_source"), False)}
    if "new_name" in value:
        result["new_name"] = _name(value["new_name"])
    for key in REVISION_FIELDS:
        if key in value:
            result[key] = validate_revision(value[key])
    return {**result, **validate_binding(value)}
