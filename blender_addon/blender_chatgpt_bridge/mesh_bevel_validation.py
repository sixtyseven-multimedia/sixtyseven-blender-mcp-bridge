"""Validate semantic selection and bounded Bevel fields."""
from .modeling_session import FIELDS as BINDING_FIELDS, validate_binding
from .modifier_extensions import EXTENSIONS
from .selection_validation import _enum, _object, validate_revision, validate_selection, validate_tag
from .validation import _add_modifier, _allowed, _bool, _name
from .protocol import BridgeError

FIELDS = {"width", "segments", "limit_method", *EXTENSIONS["bevel"]}
REVISION_FIELDS = ("expected_object_revision", "expected_tag_revision", "expected_selection_digest")


def _bad(message):
    raise BridgeError("VALIDATION_ERROR", message)


def validate_mesh_bevel(args):
    value = _object(args)
    _allowed(value, {"name", "new_name", "selection", "expected_mesh_revision", "retire_source", "tag_result",
                    *REVISION_FIELDS} | FIELDS | BINDING_FIELDS)
    name = _name(value.get("name"))
    selection = validate_selection(value.get("selection"))
    if any(criterion["by"] == "role" for criterion in selection["criteria"]):
        _bad("Standalone Bevel cannot resolve intra-call roles.")
    fields = _add_modifier({"object_name": name, "modifier_type": "bevel",
                            "affect": "edges", "clamp_overlap": True, **{k: value[k] for k in FIELDS & value.keys()}})
    fields.pop("object_name")
    fields.pop("modifier_type")
    if fields["segments"] > 32:
        _bad("Mesh bevel accepts at most 32 segments.")
    if selection["domain"] != fields["affect"]:
        _bad("Selection domain must match the Bevel affect mode.")
    result = {"name": name, "selection": selection,
              "expected_mesh_revision": validate_revision(value.get("expected_mesh_revision")),
              "retire_source": _bool(value.get("retire_source"), False), **fields, **validate_binding(value)}
    for key in REVISION_FIELDS:
        if key in value:
            result[key] = validate_revision(value[key])
    if "new_name" in value:
        result["new_name"] = _name(value["new_name"])
    if "tag_result" in value:
        if "profile_points" in fields or fields["limit_method"] == "weight":
            _bad("Role tagging is available on the BMesh Bevel path.")
        tags = value["tag_result"]
        if not isinstance(tags, list) or not 1 <= len(tags) <= 8:
            _bad("Provide one to eight tag bindings.")
        result["tag_result"] = []
        for raw in tags:
            item = _object(raw)
            _allowed(item, {"role", "tag"})
            result["tag_result"].append({"role": _enum(item.get("role"), "role", {"new_faces", "boundary_edges"}),
                                         "tag": validate_tag(item.get("tag"))})
        if len({item["tag"] for item in result["tag_result"]}) != len(tags):
            _bad("Each resulting tag must be distinct.")
    return result
