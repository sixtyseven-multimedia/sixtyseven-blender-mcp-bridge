"""Strict cleanup inputs and explicit consent for potentially lossy steps."""
from .construct_validation import REVISION_FIELDS
from .selection_validation import _enum, _object, _pattern, validate_revision, validate_selection
from .validation import _allowed, _bool, _int, _name, _number, _vec3
from .protocol import BridgeError
from .modeling_session import FIELDS as BINDING_FIELDS, validate_binding

OPERATIONS = {
    "delete": ("all", {}),
    "dissolve": ("all", {}),
    "merge_by_distance": ("vertices", {"distance":"distance"}),
    "merge_to": ("vertices", {"point":"vector"}),
    "split": ("faces", {}),
    "separate": ("vertices", {}),
    "separate_loose": ("vertices", {}),
    "triangulate": ("faces", {"quad_method":"quad","ngon_method":"ngon"}),
    "join_triangles": ("faces", {"angle":"angle"}),
    "recalculate_normals": ("faces", {}),
    "flip_normals": ("faces", {}),
    "shade": ("faces", {"smooth":"smooth"}),
    "mark": ("edges", {"sharp":"bool","seam":"bool"}),
    "assign_material_slot": ("faces", {"slot_index":"index"}),
    "remove_degenerate": ("edges", {"distance":"distance"}),
    "remove_loose": ("all", {}),
}
POTENTIAL_LOSS = {"delete", "dissolve", "merge_by_distance", "merge_to", "join_triangles",
                  "remove_degenerate", "remove_loose"}


def _bad(message):
    raise BridgeError("VALIDATION_ERROR", message)


def _step(raw):
    value = _object(raw)
    kind = _enum(value.get("type"), "type", OPERATIONS)
    domain, fields = OPERATIONS[kind]
    _allowed(value, {"type", "step_id", "selection"} | fields.keys())
    selection = validate_selection(value.get("selection"))
    if domain != "all" and selection["domain"] != domain:
        _bad(f"{kind} requires a {domain} selection.")
    if any(criterion["by"] == "role" for criterion in selection["criteria"]):
        _bad("Cleanup selections do not accept intra-call construction roles.")
    out = {"type": kind, "selection": selection,
           "step_id": _pattern(value.get("step_id"), r"[A-Za-z0-9_-]{1,32}", "Invalid cleanup step ID.")}
    for name, field in fields.items():
        raw = value.get(name)
        if field == "vector":
            out[name] = _vec3(raw, name)
        elif field == "distance":
            out[name] = _number(raw, name, 1e-8, 100, 0.0001)
        elif field == "angle":
            out[name] = _number(raw, name, 0, 180, 40)
        elif field == "bool" and name in value:
            out[name] = _bool(raw)
        elif field == "smooth":
            out[name] = _bool(raw, True)
        elif field == "index":
            out[name] = _int(raw, name, 0, 32767)
        elif field == "quad":
            out[name] = _enum(value.get(name, "beauty"), name, {"beauty", "fixed", "alternate", "shortest", "longest"})
        elif field == "ngon":
            out[name] = _enum(value.get(name, "beauty"), name, {"beauty", "ear_clip"})
    if kind == "mark" and not ({"sharp", "seam"} & out.keys()):
        _bad("Specify a seam or sharp-edge update.")
    return out


def validate_cleanup(args):
    value = _object(args)
    _allowed(value, {"name", "new_name", "steps", "expected_mesh_revision", "retire_source",
                    "allow_data_loss", *REVISION_FIELDS} | BINDING_FIELDS)
    steps = value.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 16:
        _bad("Cleanup requires one to sixteen steps.")
    checked, seen = [], set()
    allow_loss = _bool(value.get("allow_data_loss"), False)
    for raw in steps:
        step = _step(raw)
        if step["type"] in POTENTIAL_LOSS and not allow_loss:
            _bad("This step requires allow_data_loss.")
        if step["step_id"] in seen:
            _bad("Step IDs must be unique.")
        seen.add(step["step_id"])
        checked.append(step)
    result = {"name": _name(value.get("name")), "steps": checked,
              "expected_mesh_revision": validate_revision(value.get("expected_mesh_revision")),
              "retire_source": _bool(value.get("retire_source"), False), "allow_data_loss": allow_loss}
    if "new_name" in value:
        result["new_name"] = _name(value["new_name"])
    for key in REVISION_FIELDS:
        if key in value:
            result[key] = validate_revision(value[key])
    return {**result, **validate_binding(value)}
