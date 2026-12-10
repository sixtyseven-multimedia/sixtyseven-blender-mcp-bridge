"""Read-only selection and journaled mesh tag operations."""
from ..protocol import BridgeError
from ..revision import mesh_revision, object_revision, tag_revision
from ..selection import resolve_selection
from ..transaction import Journal
from .objects import _bpy


_TAG_PREFIX = "mcp_tag_"
_ATTR_DOMAIN = {"vertices": "POINT", "edges": "EDGE", "faces": "FACE"}


def _selection_object(name):
    obj = _bpy().context.scene.objects.get(name)
    if obj is None:
        raise BridgeError("OBJECT_NOT_FOUND", "Selection target does not exist in the active scene.", status=409)
    if obj.type != "MESH":
        raise BridgeError("UNSUPPORTED_OBJECT_TYPE", "Selection target must be a mesh.", status=409)
    if obj.mode == "EDIT":
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Selection target is in Edit Mode.", status=409)
    return obj


def select_elements(args, _context):
    obj = _selection_object(args["name"])
    result = resolve_selection(obj, args["selection"], offset=args["offset"], limit=args["limit"])
    result["tag_revision"] = tag_revision(obj.data)
    result["unit_scale"] = float(_bpy().context.scene.unit_settings.scale_length)
    return result


def _verify_tag_write(obj, args):
    from ..mesh_transaction import _require_source

    data = obj.data
    _require_source(obj, "new_object")
    if _bpy().context.mode != "OBJECT":
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Writing tags requires Object Mode.", status=409)
    if data.users != 1:
        raise BridgeError("GEOMETRY_REJECTED", "Tag updates require single-user mesh data.", status=409)
    if mesh_revision(data) != args["expected_mesh_revision"] or tag_revision(data) != args["expected_tag_revision"]:
        raise BridgeError("REVISION_CONFLICT", "The mesh or tag revision changed.", status=409)
    selection = args["selection"]
    requires_object = selection["space"] == "world" or any(row["by"] == "material" for row in selection["criteria"])
    expected = args.get("expected_object_revision")
    if requires_object and expected is None:
        raise BridgeError("VALIDATION_ERROR", "This selection requires expected_object_revision.")
    if expected is not None and object_revision(obj) != expected:
        raise BridgeError("REVISION_CONFLICT", "The object revision changed.", status=409)


def tag_elements(args, _context):
    import numpy as np

    obj = _selection_object(args["name"])
    _verify_tag_write(obj, args)
    data, selection = obj.data, args["selection"]
    name = _TAG_PREFIX + args["tag"]
    attrs = data.attributes
    original = attrs.get(name)
    action, domain = args["tag_action"], _ATTR_DOMAIN[selection["domain"]]
    if original is not None and (original.domain != domain or original.data_type != "BOOLEAN"):
        raise BridgeError("VALIDATION_ERROR", "Tag belongs to a different element domain or type.")
    if original is None:
        if action == "remove":
            raise BridgeError("VALIDATION_ERROR", "Tag does not exist.")
        if sum(attr.name.startswith(_TAG_PREFIX) for attr in attrs) >= 16:
            raise BridgeError("BUDGET_EXCEEDED", "Mesh already has sixteen tags.", status=409)
    size = len({"POINT": data.vertices, "EDGE": data.edges, "FACE": data.polygons}[domain])
    resolved = resolve_selection(obj, selection, limit=size)
    expected = args.get("expected_selection_digest")
    if expected is not None and resolved["digest"] != expected:
        raise BridgeError("REVISION_CONFLICT", "The selected element set changed.", status=409)
    selected = resolved["indices"]
    before = np.zeros(size, dtype=np.bool_)
    if original is not None:
        original.data.foreach_get("value", before)
    values = np.zeros(size, dtype=np.bool_) if action == "set" else before.copy()
    values[selected] = action != "remove"
    with Journal() as journal:
        if original is None or not np.array_equal(before, values):
            if original is None:
                target = attrs.new(name=name, type="BOOLEAN", domain=domain)
                journal.rollback_with(name, lambda: attrs.remove(target))
                if target.name != name:
                    raise BridgeError("GEOMETRY_REJECTED", "Unable to publish the prepared tag.", status=409)
            else:
                target = original
                journal.rollback_with(name, lambda: target.data.foreach_set("value", before))
            target.data.foreach_set("value", values)
            if mesh_revision(data) != args["expected_mesh_revision"]:
                raise BridgeError("GEOMETRY_REJECTED", "Tag update would change the mesh revision.", status=409)
            journal.note_change("modified", obj.name)
        revision = tag_revision(data)
        journal.commit()
        return {"count": int(np.count_nonzero(values)), "tag_revision": revision, "changes": journal.changes()}
