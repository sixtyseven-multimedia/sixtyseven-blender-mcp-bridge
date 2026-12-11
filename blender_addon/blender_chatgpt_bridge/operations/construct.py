"""Atomic topology construction using detached BMesh and typed selections."""
from time import monotonic

from ..mesh_transaction import build_mesh_variant
from ..protocol import BridgeError
from ..revision import object_revision, tag_revision
from ..selection import resolve_selection
from . import mesh

_DOMAINS = {"vertices": ("verts", "BMVert"), "edges": ("edges", "BMEdge"), "faces": ("faces", "BMFace")}
_LIMIT = 400_000


def _fail(message, code="GEOMETRY_REJECTED", **details):
    raise BridgeError(code, message, status=409, details=details or None)


class WorkingObject:
    def __init__(self, source, data):
        self.data = data
        self.matrix_world = source.matrix_world
        self.material_slots = source.material_slots
        self.name = source.name


def _indices(bm, refs):
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table()
        seq.index_update()
    return {key: [element.index for element in values if element.is_valid] for key, values in refs.items()}


def _size(bm):
    return len(bm.verts) + len(bm.edges) + len(bm.faces) + sum(len(face.verts) for face in bm.faces)


def _cost(step, elements, adjacent):
    kind = step["type"]
    if kind in {"subdivide", "loop_cut"}:
        return 12 * (step["cuts"] + 1) ** 2 * max(adjacent, len(elements), 1)
    if kind == "grid_fill":
        return 12 * (len(elements) // 4 + 1) ** 2
    if kind == "spin":
        return 20 * (step["segments"] + 1) * len(elements)
    if kind in {"mirror", "duplicate"}:
        return 8 * max(adjacent, len(elements))
    return 32 * max(adjacent, len(elements))


def _with_geometry(selection):
    verts, edges, faces = set(), set(), set()
    for element in selection:
        if hasattr(element, "verts"):
            verts.update(element.verts)
        else:
            verts.add(element)
        if hasattr(element, "edges"):
            edges.update(element.edges)
            faces.add(element)
        elif hasattr(element, "verts"):
            edges.add(element)
    return list(verts), list(edges), list(faces)


def _selected_edges(edges):
    if not edges:
        _fail("This operation requires connected edges.")
    return edges


def _grid_fill(bm, edges):
    """Fill one even cycle with a quad grid interpolated from four boundary arcs."""
    adjacent = {}
    for edge in edges:
        if not (edge.is_boundary or edge.is_wire):
            _fail("Grid fill requires boundary or wire edges.")
        a, b = edge.verts
        adjacent.setdefault(a, []).append(b)
        adjacent.setdefault(b, []).append(a)
    if not 4 <= len(adjacent) <= 512 or len(adjacent) % 2 or any(len(row) != 2 for row in adjacent.values()):
        _fail("Grid fill requires one even boundary loop with four to 512 vertices.")
    start = min(adjacent, key=lambda vertex: vertex.index)
    order = [start, min(adjacent[start], key=lambda vertex: vertex.index)]
    visited = set(order)
    while True:
        a, b = adjacent[order[-1]]
        next_vertex = a if b == order[-2] else b
        if next_vertex == start:
            break
        if next_vertex in visited:
            _fail("Grid fill requires a simple boundary loop.")
        order.append(next_vertex)
        visited.add(next_vertex)
    if len(order) != len(adjacent):
        _fail("Grid fill requires a single connected boundary loop.")
    across = len(order) // 4
    down = len(order) // 2 - across
    grid = {}
    for i in range(across + 1):
        grid[i, 0] = order[i]
        grid[i, down] = order[(2 * across + down - i) % len(order)]
    for j in range(1, down):
        grid[0, j] = order[-j]
        grid[across, j] = order[across + j]
    for j in range(1, down):
        t = j / down
        for i in range(1, across):
            s = i / across
            left_right = grid[0, j].co.lerp(grid[across, j].co, s)
            top_bottom = grid[i, 0].co.lerp(grid[i, down].co, t)
            corners = grid[0, 0].co.lerp(grid[across, 0].co, s).lerp(
                grid[0, down].co.lerp(grid[across, down].co, s), t)
            grid[i, j] = bm.verts.new(left_right + top_bottom - corners)
    for j in range(down):
        for i in range(across):
            bm.faces.new((grid[i, j], grid[i + 1, j], grid[i + 1, j + 1], grid[i, j + 1]))


def _apply(bmesh, bm, step, geom):
    from math import radians
    from mathutils import Matrix, Vector

    kind = step["type"]
    verts, edges, faces = _with_geometry(geom)
    before = set(bm.verts), set(bm.edges), set(bm.faces)
    explicit = {}
    if kind == "extrude":
        extruded = bmesh.ops.extrude_face_region(bm, geom=[*edges, *faces], use_keep_orig=False)["geom"]
        cap = [face for face in extruded if isinstance(face, bmesh.types.BMFace)]
        extruded_verts = set(vert for vert in extruded if isinstance(vert, bmesh.types.BMVert))
        bmesh.ops.translate(bm, verts=list(extruded_verts), vec=Vector(step["delta"]))
        explicit["cap", "faces"] = [face for face in cap if all(vert in extruded_verts for vert in face.verts)]
        explicit["side", "faces"] = [face for face in bm.faces if face not in before[2]
                                      and any(vert in extruded_verts for vert in face.verts)
                                      and any(vert not in extruded_verts for vert in face.verts)]
        explicit["rim_edges", "edges"] = [edge for edge in bm.edges if edge not in before[1]
                                          and all(vert in extruded_verts for vert in edge.verts)]
    elif kind == "inset":
        result = bmesh.ops.inset_region(bm, faces=faces, thickness=step["thickness"], depth=step["depth"],
                                        use_boundary=True, use_even_offset=True)
        explicit["ring", "faces"] = list(result["faces"])
        explicit["inner", "faces"] = [face for face in faces if face.is_valid]
    elif kind in {"subdivide", "loop_cut"}:
        bmesh.ops.subdivide_edges(bm, edges=_selected_edges(edges), cuts=step["cuts"], use_grid_fill=True)
    elif kind == "offset_loops":
        if not edges or any(not edge.is_boundary for edge in edges):
            _fail("Offset loops requires boundary edges of one or more face regions.")
        boundary_verts = {vert for edge in edges for vert in edge.verts}
        if any(sum(edge in edges for edge in vert.link_edges) != 2 for vert in boundary_verts):
            _fail("Offset loops requires closed boundary loops.")
        result = bmesh.ops.inset_region(bm, faces=list({f for edge in edges for f in edge.link_faces}),
                                        thickness=step["thickness"], use_boundary=True,
                                        use_outset=step["outset"], use_even_offset=True)
        explicit["ring", "faces"] = list(result["faces"])
    elif kind == "bisect":
        bmesh.ops.bisect_plane(bm, geom=[*verts, *edges, *faces], dist=step["tolerance"],
                               plane_co=Vector(step["plane_point"]), plane_no=Vector(step["plane_normal"]).normalized(),
                               clear_outer=step["clear_outer"], clear_inner=step["clear_inner"])
    elif kind == "spin":
        if not edges or faces:
            _fail("Spin requires an edge profile.")
        result = bmesh.ops.spin(bm, geom=[*verts, *edges], cent=Vector(step["center"]), axis=Vector(step["axis"]),
                                dvec=Vector(), angle=radians(step["angle_deg"]), steps=step["segments"],
                                use_duplicate=False, use_merge=abs(step["angle_deg"]) == 360)
        explicit["end", "edges"] = [edge for edge in result["geom_last"]
                                     if isinstance(edge, bmesh.types.BMEdge) and edge.is_valid]
    elif kind == "bridge":
        if not edges or any(not edge.is_boundary and not edge.is_wire for edge in edges):
            _fail("Bridge requires boundary or wire loops.")
        bmesh.ops.bridge_loops(bm, edges=edges, use_pairs=True)
    elif kind == "fill":
        bmesh.ops.edgenet_fill(bm, edges=_selected_edges(edges))
    elif kind == "grid_fill":
        _grid_fill(bm, edges)
    elif kind == "fill_holes":
        bmesh.ops.holes_fill(bm, edges=_selected_edges(edges), sides=step["max_sides"])
    else:
        duplicates = bmesh.ops.duplicate(bm, geom=[*verts, *edges, *faces])["geom"]
        new_verts = [element for element in duplicates if isinstance(element, bmesh.types.BMVert)]
        if kind == "duplicate":
            bmesh.ops.translate(bm, verts=new_verts, vec=Vector(step["delta"]))
        else:
            scale = [1.0, 1.0, 1.0]
            axis = "xyz".index(step["axis"])
            scale[axis] = -1.0
            center = Vector()
            center[axis] = step["origin"]
            matrix = Matrix.Translation(center) @ Matrix.Diagonal((*scale, 1)) @ Matrix.Translation(-center)
            bmesh.ops.transform(bm, matrix=matrix, verts=new_verts)
            copied_faces = [item for item in duplicates if isinstance(item, bmesh.types.BMFace)]
            bmesh.ops.reverse_faces(bm, faces=copied_faces)
    for seq, previous, domain in zip((bm.verts, bm.edges, bm.faces), before, _DOMAINS):
        explicit[{"vertices": "new_vertices", "edges": "new_edges", "faces": "new_faces"}[domain], domain] = [
            element for element in seq if element not in previous]
    return {key: values for key, values in explicit.items() if values}


def _tag_result(data, indexes, step):
    domains = {"vertices": "POINT", "edges": "EDGE", "faces": "FACE"}
    for binding in step["tag_result"]:
        matching = [(domain, ids) for (step_id, role, domain), ids in indexes.items()
                    if step_id == step["step_id"] and role == binding["role"] and ids]
        if len(matching) != 1:
            _fail("Requested tag role is missing or ambiguous.")
        domain, ids = matching[0]
        name = "mcp_tag_" + binding["tag"]
        attribute = data.attributes.get(name)
        if attribute is not None and (attribute.domain != domains[domain] or attribute.data_type != "BOOLEAN"):
            _fail("The requested tag has a different domain or type.")
        if attribute is None:
            if sum(item.name.startswith("mcp_tag_") for item in data.attributes) >= 16:
                _fail("The mesh exceeds the tag budget.", "BUDGET_EXCEEDED")
            attribute = data.attributes.new(name=name, type="BOOLEAN", domain=domains[domain])
        selected = set(ids)
        attribute.data.foreach_set("value", [i in selected for i in range(len(attribute.data))])


def mesh_construct(args, _context):
    import bmesh

    bpy = mesh._bpy()
    source = mesh._source(args["name"])
    bpy.context.view_layer.update()
    world = any(step["selection"]["space"] == "world" for step in args["steps"])
    criteria = [criterion for step in args["steps"] for criterion in step["selection"]["criteria"]]
    reads_tags = any(c["by"] == "tag" or c.get("of", {}).get("by") == "tag" for c in criteria)
    if (world and "expected_object_revision" not in args) or (reads_tags and "expected_tag_revision" not in args):
        _fail("Selection requires the matching tag or object revision.", "VALIDATION_ERROR")
    if "expected_tag_revision" in args and tag_revision(source.data) != args["expected_tag_revision"]:
        _fail("The tag revision changed.", "REVISION_CONFLICT")
    object_revision(source)
    deadline = monotonic() + 9
    reports = []

    def edit(data):
        bm = bmesh.new()
        try:
            if len(data.vertices) + len(data.edges) + len(data.polygons) + len(data.loops) > _LIMIT:
                _fail("Source exceeds construction budget.", "BUDGET_EXCEEDED")
            bm.from_mesh(data)
            working = WorkingObject(source, data)
            known_roles = {}
            for i, step in enumerate(args["steps"]):
                try:
                    selection = step["selection"]
                    domain = selection["domain"]
                    seq = getattr(bm, _DOMAINS[domain][0])
                    indexes = _indices(bm, known_roles)
                    resolved = resolve_selection(working, selection, roles=indexes, limit=len(seq))
                    if i == 0 and args.get("expected_selection_digest", resolved["digest"]) != resolved["digest"]:
                        _fail("The selected set changed.", "REVISION_CONFLICT")
                    chosen = [seq[index] for index in resolved["indices"]]
                    adjacent = sum(len(item.verts) if domain == "faces" else 1 for item in chosen)
                    if monotonic() >= deadline or _size(bm) + _cost(step, chosen, adjacent) > _LIMIT:
                        _fail("Construction estimate exceeds the transaction budget.", "BUDGET_EXCEEDED")
                    roles = _apply(bmesh, bm, step, chosen)
                    if not roles:
                        _fail("Construction did not produce new elements.")
                    if monotonic() >= deadline or _size(bm) > _LIMIT:
                        _fail("Construction exceeds the transaction budget.", "BUDGET_EXCEEDED")
                    bm.normal_update()
                    bm.to_mesh(data)
                    data.update()
                    for (role, role_domain), values in roles.items():
                        known_roles[step["step_id"], role, role_domain] = values
                    if step.get("tag_result"):
                        indexes = _indices(bm, known_roles)
                        _tag_result(data, indexes, step)
                        bm.free()
                        bm = bmesh.new()
                        bm.from_mesh(data)
                        for (step_id, role, role_domain), element_ids in indexes.items():
                            seq = getattr(bm, _DOMAINS[role_domain][0])
                            seq.ensure_lookup_table()
                            known_roles[step_id, role, role_domain] = [seq[index] for index in element_ids]
                    reports.append({"step_id": step["step_id"], "selected": len(chosen),
                                    "roles": {role: len(values) for (role, _), values in roles.items()}})
                except BridgeError as error:
                    error.details = {**(error.details or {}), "failed_step": i, "step_id": step["step_id"], "reason": error.code}
                    raise
        finally:
            bm.free()

    def validate(data):
        mesh._check_geometry(data)
        if source.data.has_custom_normals and not data.has_custom_normals:
            _fail("Construction would discard custom normal data.")

    result, revision, changes = build_mesh_variant(
        bpy, source, args["expected_mesh_revision"], edit, validate,
        new_name=args.get("new_name"), retire_source=args["retire_source"],
        expected_object_revision=args.get("expected_object_revision"))
    return {"name": result.name, "mesh_revision": revision, "object_revision": object_revision(result),
            "changes": changes, "steps": reports}
