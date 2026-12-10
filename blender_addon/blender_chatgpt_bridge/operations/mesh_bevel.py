"""Bounded edge/vertex bevel with BMesh and evaluated custom profiles."""
import math

from ..geometry_common import preflight_evaluation
from ..mesh_transaction import build_mesh_variant
from ..modifier_extensions import configure_modifier_extensions
from ..protocol import BridgeError
from ..revision import object_revision, tag_revision
from ..mesh_bevel_validation import FIELDS
from ..selection import resolve_selection
from . import mesh
from .construct import WorkingObject, _indices, _size, _tag_result

_LIMIT = 400_000


def _error(message, code="GEOMETRY_REJECTED", **details):
    raise BridgeError(code, message, status=409, details=details or None)


def _filtered(bmesh, data, ids, fields):
    domain = fields["affect"]
    if fields["limit_method"] != "angle":
        return ids
    bm = bmesh.new()
    try:
        bm.from_mesh(data)
        _indices(bm, {})
        if domain != "edges":
            _error("An angle filter requires an edge bevel.")
        threshold = math.radians(fields.get("angle_limit_deg", 30))
        return [i for i in ids if bm.edges[i].is_manifold and bm.edges[i].calc_face_angle() >= threshold]
    finally:
        bm.free()


def _evaluated(bpy, data, ids, fields):
    domain = "EDGE" if fields["affect"] == "edges" else "POINT"
    source_weights = data.attributes.get("bevel_weight_edge" if domain == "EDGE" else "bevel_weight_vert")
    use_weights = fields["limit_method"] == "weight"
    if use_weights and (source_weights is None or source_weights.domain != domain or source_weights.data_type != "FLOAT"):
        _error("The mesh has no compatible bevel weight attribute.")
    weights = data.attributes.new("mcp_bevel_filter", "FLOAT", domain)
    weights_name = weights.name
    results = [0.0] * len(weights.data)
    for index in ids:
        results[index] = max(0.0, min(1.0, source_weights.data[index].value)) if use_weights else 1.0
    selected = sum(weight > 0 for weight in results)
    if not selected:
        _error("No selected elements have a positive bevel weight.", "SELECTION_EMPTY")
    weights.data.foreach_set("value", results)
    target = bpy.data.objects.new("Bridge Bevel Temporary", data)
    output = None
    try:
        bpy.context.scene.collection.objects.link(target)
        modifier = target.modifiers.new("Bridge Bevel", "BEVEL")
        modifier.width = fields["width"]
        modifier.segments = fields["segments"]
        modifier.limit_method = "WEIGHT"
        if domain == "EDGE":
            modifier.edge_weight = weights_name
        else:
            modifier.vertex_weight = weights_name
        configure_modifier_extensions(modifier, "bevel", fields)
        preflight_evaluation(target)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        output = bpy.data.meshes.new_from_object(target.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        if output is None:
            _error("Bevel did not produce geometry.")
        scratch = output.attributes.get(weights_name)
        if scratch is not None:
            output.attributes.remove(scratch)
        output.use_fake_user = False
        return output, selected
    except Exception:
        if output is not None:
            bpy.data.meshes.remove(output)
        raise
    finally:
        bpy.data.objects.remove(target, do_unlink=True)


def _bmesh(bmesh, data, ids, args):
    fields = args["bevel"]
    bm = bmesh.new()
    try:
        bm.from_mesh(data)
        _indices(bm, {})
        seq = bm.edges if fields["affect"] == "edges" else bm.verts
        if _size(bm) + 32 * (fields["segments"] + 1) ** 2 * len(ids) > _LIMIT:
            _error("The Bevel estimate exceeds the topology budget.", "BUDGET_EXCEEDED")
        kind = fields.get("offset_type", "offset")
        result = bmesh.ops.bevel(
            bm, geom=[seq[index] for index in ids], affect=fields["affect"].upper(),
            offset=fields["width_pct"] if kind == "percent" else fields["width"], offset_type=kind.upper(),
            segments=fields["segments"], profile=fields.get("profile_shape", 0.5),
            clamp_overlap=fields["clamp_overlap"], material=fields.get("material_slot", -1),
            loop_slide=fields.get("loop_slide", True), mark_sharp=fields.get("mark_sharp", False),
            harden_normals=fields.get("harden_normals", False),
            face_strength_mode=fields.get("face_strength", "none").upper(),
            miter_outer=fields.get("miter_outer", "sharp").upper(), miter_inner=fields.get("miter_inner", "sharp").upper(),
            spread=fields.get("spread", 0.1), vmesh_method={"adjacent": "ADJ", "cutoff": "CUTOFF"}[fields.get("intersection_method", "adjacent")])
        new_faces = set(result["faces"])
        if not new_faces:
            _error("Bevel did not produce faces.")
        boundary = {edge for face in new_faces for edge in face.edges if
                    edge.is_boundary or any(neighbor not in new_faces for neighbor in edge.link_faces)}
        if _size(bm) > _LIMIT:
            _error("The Bevel result exceeds the topology budget.", "BUDGET_EXCEEDED")
        refs = {("bevel", "new_faces", "faces"): new_faces, ("bevel", "boundary_edges", "edges"): boundary}
        indexes = _indices(bm, refs)
        bm.normal_update()
        bm.to_mesh(data)
        data.update()
        if args.get("tag_result"):
            _tag_result(data, indexes, {"step_id": "bevel", "tag_result": args["tag_result"]})
        return {"new_faces": len(new_faces), "boundary_edges": len(boundary)}
    finally:
        bm.free()


def mesh_bevel(args, _context):
    import bmesh

    bpy = mesh._bpy()
    source = mesh._source(args["name"])
    bpy.context.view_layer.update()
    selection = args["selection"]
    fields = {k: args[k] for k in FIELDS & args.keys()}
    if selection["space"] == "world" and "expected_object_revision" not in args:
        _error("World selection requires an object revision.", "VALIDATION_ERROR")
    if any(row["by"] == "tag" or row.get("of", {}).get("by") == "tag" for row in selection["criteria"]) and "expected_tag_revision" not in args:
        _error("Tag selection requires a tag revision.", "VALIDATION_ERROR")
    if "expected_tag_revision" in args and tag_revision(source.data) != args["expected_tag_revision"]:
        _error("The tag revision changed.", "REVISION_CONFLICT")
    object_revision(source)
    if fields.get("material_slot", -1) >= len(source.material_slots):
        _error("Bevel material slot is out of range.", "VALIDATION_ERROR")
    details = {}

    def change(data):
        proxy = WorkingObject(source, data)
        sequence = data.edges if fields["affect"] == "edges" else data.vertices
        resolved = resolve_selection(proxy, selection, limit=len(sequence))
        if args.get("expected_selection_digest", resolved["digest"]) != resolved["digest"]:
            _error("The selected set changed.", "REVISION_CONFLICT")
        ids = _filtered(bmesh, data, resolved["indices"], fields)
        if not ids:
            _error("The bevel filter matched no elements.", "SELECTION_EMPTY")
        if "profile_points" in fields or fields["limit_method"] == "weight":
            output, count = _evaluated(bpy, data, ids, fields)
            before, after = len(data.polygons), len(output.polygons)
            if after <= before:
                bpy.data.meshes.remove(output)
                _error("Bevel did not produce faces.")
            details.update(selected=count, backend="evaluated_modifier")
            return output
        details.update(selected=len(ids), backend="bmesh", roles=_bmesh(bmesh, data, ids, {**args, "bevel": fields}))
        return None

    result, revision, changes = build_mesh_variant(
        bpy, source, args["expected_mesh_revision"], change, mesh._check_geometry,
        new_name=args.get("new_name"), retire_source=args["retire_source"],
        expected_object_revision=args.get("expected_object_revision"))
    return {"name": result.name, "mesh_revision": revision, "object_revision": object_revision(result),
            "changes": changes, **details}
