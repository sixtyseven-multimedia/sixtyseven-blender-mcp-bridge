"""Strict, Blender-independent validation for H8 selections."""
import re

from .h8_fields import H8_FIELDS
from .protocol import BridgeError
from .validation import _allowed, _bool, _int, _name, _number, _vec3

DOMAINS = {"vertices", "edges", "faces"}
AXES = {sign + axis for axis in "xyz" for sign in "+-"}
ROLE_NAMES = {"cap", "side", "rim_edges", "inner", "ring", "new_faces", "boundary_edges",
              "new_edges", "new_vertices", "end", "affected"}
MAX_INDEX = 2 ** 53 - 1
MAX_INDEXES = 262_144
_DIRECTION_FIELDS = {"axis", "vector", "within_deg"}
_FIELDS = {
    "everything": set(), "indices": {"indices", "mesh_revision"}, "tag": {"name"},
    "box": {"min", "max", "anchor"}, "direction": _DIRECTION_FIELDS | {"edge_relation"},
    "extreme": {"axis", "side", "within", "within_rel", "scope"},
    "dihedral": {"min_deg", "max_deg", "convexity"}, "rim": {"of", "ring"},
    "material": {"slot_index"}, "boundary": set(), "non_manifold": set(),
    "valence": {"min", "max"}, "loop": {"seed"}, "ring": {"seed"},
    "linked": {"seed", "limit_deg"}, "radius": {"center", "radius"}, "role": {"step_id", "role"},
}
_DOMAINS_BY_CRITERION = {
    "dihedral": {"edges"}, "rim": {"edges"}, "material": {"faces"}, "boundary": {"edges"},
    "non_manifold": {"vertices", "edges"}, "valence": {"vertices"}, "loop": {"edges"}, "ring": {"edges"},
}


def _fail(message):
    raise BridgeError("VALIDATION_ERROR", message)


def _object(value):
    if not isinstance(value, dict) or any(entry is None for entry in value.values()):
        _fail("Expected a selection object without null fields.")
    return value


def _enum(value, field, choices):
    if not isinstance(value, str) or value not in choices:
        raise BridgeError("VALIDATION_ERROR", f"{field} has an unsupported value.",
                          details={"issues": [{"path": [field], "message": "Unsupported value.",
                                               "allowed": sorted(choices)}]})
    return value


def _pattern(value, pattern, message):
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        _fail(message)
    return value


def validate_tag(value):
    return _pattern(value, r"[a-z0-9_]{1,32}", "Invalid tag name.")


def validate_revision(value):
    return _pattern(value, r"[0-9a-f]{64}", "Expected a lowercase SHA-256 revision.")


def _range(value, low_field, high_field, convert):
    lo, hi = convert(value.get(low_field), low_field), convert(value.get(high_field), high_field)
    if lo > hi:
        _fail(f"{low_field} must be at most {high_field}.")
    return {low_field: lo, high_field: hi}


def _index(value, field):
    return _int(value, field, 0, MAX_INDEX)


def _criterion(value, domain, restrict_region=False):
    item = _object(value)
    by = _enum(item.get("by"), "by", {"tag", "direction"} if restrict_region else _FIELDS.keys())
    _allowed(item, {"by"} | (_DIRECTION_FIELDS if restrict_region and by == "direction" else _FIELDS[by]))
    if domain not in _DOMAINS_BY_CRITERION.get(by, DOMAINS):
        _fail("Selection criterion is not available in this element domain.")
    result = {"by": by}
    if by == "indices":
        indexes = item.get("indices")
        if not isinstance(indexes, list) or len(indexes) > MAX_INDEXES:
            _fail("Too many selection indices or invalid index list.")
        indexes = [_index(value, "indices") for value in indexes]
        if len(set(indexes)) != len(indexes):
            _fail("Selection indices must be unique.")
        result["indices"] = indexes
        if "mesh_revision" in item:
            result["mesh_revision"] = validate_revision(item["mesh_revision"])
    elif by == "tag":
        result["name"] = validate_tag(item.get("name"))
    elif by == "box":
        result.update(min=_vec3(item.get("min"), "min"), max=_vec3(item.get("max"), "max"),
                      anchor=_enum(item.get("anchor", "center"), "anchor", {"center", "all_vertices", "any_vertex"}))
        if any(lo > hi for lo, hi in zip(result["min"], result["max"])):
            _fail("Box min must not exceed max.")
    elif by == "direction":
        if ("axis" in item) == ("vector" in item):
            _fail("Provide exactly one direction axis or vector.")
        if "axis" in item:
            result["axis"] = _enum(item["axis"], "axis", AXES)
        else:
            result["vector"] = _vec3(item["vector"], "vector")
            if not any(result["vector"]):
                _fail("Direction vector must be nonzero.")
        result["within_deg"] = _number(item.get("within_deg"), "within_deg", 0, 90, 20)
        if "edge_relation" in item and domain != "edges":
            _fail("edge_relation is valid only for edges.")
        if domain == "edges":
            result["edge_relation"] = _enum(item.get("edge_relation", "parallel"), "edge_relation",
                                            {"parallel", "perpendicular"})
    elif by == "extreme":
        result.update(axis=_enum(item.get("axis"), "axis", AXES),
                      side=_enum(item.get("side"), "side", {"min", "max"}),
                      scope=_enum(item.get("scope", "object"), "scope", {"object", "component"}))
        if "within" in item and "within_rel" in item:
            _fail("Specify only one extent tolerance.")
        key = "within" if "within" in item else "within_rel"
        result[key] = _number(item.get(key), key, 0, 1_000_000, 1e-4 if key == "within_rel" else None)
    elif by == "dihedral":
        result.update(_range(item, "min_deg", "max_deg", lambda value, field: _number(value, field, 0, 180)),
                      convexity=_enum(item.get("convexity", "any"), "convexity", {"any", "convex", "concave"}))
    elif by == "rim":
        result.update(of=_criterion(item.get("of"), "faces", restrict_region=True),
                      ring=_enum(item.get("ring", "all"), "ring", {"all", "outer", "inner"}))
    elif by == "material":
        result["slot_index"] = _index(item.get("slot_index"), "slot_index")
    elif by == "valence":
        result.update(_range(item, "min", "max", _index))
    elif by in {"loop", "ring", "linked"}:
        result["seed"] = _index(item.get("seed"), "seed")
        if "limit_deg" in item:
            result["limit_deg"] = _number(item["limit_deg"], "limit_deg", 0, 180)
    elif by == "radius":
        result.update(center=_vec3(item.get("center"), "center"),
                      radius=_number(item.get("radius"), "radius", 0, 1_000_000))
    elif by == "role":
        result.update(step_id=_pattern(item.get("step_id"), r"[A-Za-z0-9_-]{1,32}", "Invalid step ID."),
                      role=_enum(item.get("role"), "role", ROLE_NAMES))
    return result


def validate_selection(value):
    item = _object(value)
    _allowed(item, {"domain", "space", "combine", "criteria", "grow", "invert", "expected_count"})
    domain = _enum(item.get("domain"), "domain", DOMAINS)
    criteria = item.get("criteria")
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= 8:
        _fail("Selection requires one to eight criteria.")
    result = {
        "domain": domain, "space": _enum(item.get("space", "object"), "space", {"object", "world"}),
        "combine": _enum(item.get("combine", "all"), "combine", {"all", "any"}),
        "criteria": [_criterion(criterion, domain) for criterion in criteria],
        "grow": _int(item.get("grow"), "grow", 0, 32, 0), "invert": _bool(item.get("invert"), False),
    }
    if "expected_count" in item:
        expected = _object(item["expected_count"])
        _allowed(expected, {"min", "max"})
        result["expected_count"] = _range(expected, "min", "max", _index)
    return result


def validate_select_elements(args):
    _object(args)
    _allowed(args, {"name", "selection", "offset", "limit"})
    selection = validate_selection(args.get("selection"))
    if any(criterion["by"] == "role" for criterion in selection["criteria"]):
        _fail("Roles are available only inside a modeling operation.")
    return {"name": _name(args.get("name")), "selection": selection,
            "offset": _int(args.get("offset"), "offset", 0, MAX_INDEX, 0),
            "limit": _int(args.get("limit"), "limit", 1, 4096, 4096)}


def validate_tag_elements(args):
    _object(args)
    _allowed(args, {"name", "selection", "tag", "tag_action", "expected_mesh_revision",
                    "expected_tag_revision", "expected_object_revision", "expected_selection_digest",
                    "operation_id", "expected_session_id"})
    selection = validate_selection(args.get("selection"))
    if any(criterion["by"] == "role" for criterion in selection["criteria"]):
        _fail("Roles are available only inside a modeling operation.")
    operation_id = _pattern(args.get("operation_id"),
                            r"[A-Za-z0-9_-]{1," + str(H8_FIELDS["MAX_OPERATION_ID"]) + r"}",
                            "Invalid operation ID.")
    session = _pattern(args.get("expected_session_id"),
                       r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
                       "Invalid expected session ID.")
    result = {
        "name": _name(args.get("name")), "selection": selection, "tag": validate_tag(args.get("tag")),
        "tag_action": _enum(args.get("tag_action"), "tag_action", {"set", "add", "remove"}),
        "expected_mesh_revision": validate_revision(args.get("expected_mesh_revision")),
        "expected_tag_revision": validate_revision(args.get("expected_tag_revision")),
        "operation_id": operation_id, "expected_session_id": session
    }
    for key in ("expected_object_revision", "expected_selection_digest"):
        if key in args:
            result[key] = validate_revision(args[key])
    return result
