"""World-space cuts on disposable preview geometry only."""
import bmesh
from mathutils import Vector
from ..protocol import BridgeError


def cut(mesh, matrix, section, info, bpy, scene, own):
    normal = Vector((0, 0, 0))
    normal["xyz".index(section["axis"])] = 1
    point = normal * section["offset"]
    bm = bmesh.new()
    cap = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.transform(matrix)
        closed = all(edge.is_manifold for edge in bm.edges)
        positive = section["keep"] == "positive"
        result = bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces],
                                        dist=1e-6, plane_co=point, plane_no=normal,
                                        clear_inner=positive, clear_outer=not positive)
        edges = [e for e in result["geom_cut"] if isinstance(e, bmesh.types.BMEdge)
                 and e.is_valid and e.is_boundary]
        if edges and closed:
            if len(edges) > 8192:
                raise BridgeError("BUDGET_EXCEEDED", "Section outline is too complex.", status=409)
            vertices = {}
            for edge in edges:
                for v in edge.verts:
                    if v not in vertices:
                        vertices[v] = cap.verts.new(v.co)
                cap.edges.new(tuple(vertices[v] for v in edge.verts))
            if all(len(v.link_edges) == 2 for v in cap.verts):
                bmesh.ops.triangle_fill(cap, edges=list(cap.edges), normal=-normal if positive else normal,
                                        use_beauty=True)
            if cap.faces:
                data = own(bpy.data.meshes, bpy.data.meshes.new("Preview section"))
                cap.to_mesh(data)
                body = own(bpy.data.objects, bpy.data.objects.new("Section cap", data))
                scene.collection.objects.link(body)
                body.color = (1, .24, .025, 1)
            else:
                closed = False
        if not closed:
            info["section_uncapped"] = True
            warnings = info.setdefault("warnings", [])
            if "SECTION_UNCAPPED" not in warnings:
                warnings.append("SECTION_UNCAPPED")
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        cap.free()
        bm.free()
