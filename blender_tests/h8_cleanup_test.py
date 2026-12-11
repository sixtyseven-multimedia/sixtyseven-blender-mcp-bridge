"""Check sixteen cleanup edits, attribute retention and rollback with separated parts."""
from pathlib import Path
import math
import json
import sys
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import mesh
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision

assert bpy.app.background and not bpy.data.filepath
scene = bpy.context.scene
ctx = BridgeContext()
square = [(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)]
two = square + [(x+4,y,z) for x,y,z in square]


def make(name, points, edges=(), faces=()):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, edges, faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    return obj


def step(kind, domain, criterion=None, **options):
    return {"type": kind, "step_id": kind,
            "selection": {"domain": domain, "criteria": [criterion or {"by":"everything"}]}, **options}


def edit(obj, steps, label, **extra):
    return dispatch("mesh_cleanup", {"operation_id": "test", "expected_session_id": "00000000-0000-4000-8000-000000000001", "name": obj.name, "new_name": label, "steps": steps,
        "expected_mesh_revision": mesh_revision(obj.data), **extra}, ctx)


def sizes(data):
    return tuple(map(len,(data.vertices,data.edges,data.polygons)))


panel = make("Panel", square, (), [(0,1,2,3)])
triangles = make("Triangles", square, (), [(0,1,2),(0,2,3)])
double = make("Double", two, (), [(0,1,2,3),(4,5,6,7)])
triplet = make("Triplet", two+[(x+8,y,z) for x,y,z in square],
               (), [(0,1,2,3),(4,5,6,7),(8,9,10,11)])
without_weld = make("WithoutWeld", square+[(1.01,1,0)], (), [(0,1,2,3)])
degenerate = make("Degenerate", square+[(1.00001,1,0)], [(2,4)], [(0,1,2,3)])
loose = make("Loose", square+[(4,4,0)], (), [(0,1,2,3)])
inverted = make("Inverted", square, (), [(3,2,1,0)])
cube = scene.objects["Cube"]
cube.data.update()
rhs = {"by":"box","min":[2,-2,-1],"max":[10,2,1],"anchor":"center"}
short = {"by":"extreme","axis":"+x","side":"max","within":0.001}
diag = {"by":"indices","mesh_revision":mesh_revision(triangles.data),
        "indices":[next(e.index for e in triangles.data.edges if set(e.vertices)=={0,2})]}
cases = [
    (double, step("delete","faces",rhs), (4,4,1), True),
    (triangles, step("dissolve","edges",diag), (4,4,1), True),
    (without_weld, step("merge_by_distance","vertices", distance=0.1), (4,4,1), True),
    (without_weld, step("merge_to","vertices",{"by":"radius","center":[1,1,0],"radius":0.1},
                        point=[1,1,0]), (4,4,1), True),
    (triangles, step("split","faces", {"by":"indices","indices":[0]}), (6,6,2), False),
    (double, step("separate","vertices",rhs), (4,4,1), False),
    (triplet, step("separate_loose","vertices"), (4,4,1), False),
    (panel, step("triangulate","faces"), (4,5,2), False),
    (triangles, step("join_triangles","faces"), (4,4,1), True),
    (cube, step("recalculate_normals","faces"), (8,12,6), False),
    (inverted, step("flip_normals","faces"), (4,4,1), False),
    (panel, step("shade","faces"), (4,4,1), False),
    (panel, step("mark","edges", sharp=True,seam=True), (4,4,1), False),
    (panel, step("assign_material_slot","faces",slot_index=1), (4,4,1), False),
    (degenerate, step("remove_degenerate","edges",short,distance=0.001), (4,4,1), True),
    (loose, step("remove_loose","vertices"), (4,4,1), True),
]
matrix = {}
for obj in {source for source, _, _, _ in cases}:
    data = obj.data
    for i in range(2):
        data.materials.append(bpy.data.materials.new(f"{obj.name} {i}"))
    color = data.color_attributes.new(name="CleanupColor", type="FLOAT_COLOR", domain="POINT")
    for item in color.data:
        item.color = (0.25, 0.5, 0.75, 1)
    tag = data.attributes.new(name="mcp_tag_cleanup", type="BOOLEAN", domain="POINT")
    tag.data[0].value = True
    uv = data.uv_layers.new(name="CleanupUV")
    for datum, loop in zip(uv.uv, data.loops):
        p = data.vertices[loop.vertex_index].co
        datum.vector = (p.x, p.y)
diag["mesh_revision"] = mesh_revision(triangles.data)

for source, action, expected, lossy in cases:
    kind = action["type"]
    label = "Cleanup_" + kind
    print("Checking", label, flush=True)
    before = mesh_revision(source.data)
    result = edit(source, [action], label, allow_data_loss=lossy)
    target = scene.objects[result["name"]]
    assert sizes(target.data) == expected, (label, sizes(target.data), expected)
    assert mesh_revision(source.data) == before and label in result["changes"]["created"]
    if kind == "separate_loose":
        assert len(result["separated"]) == 2 and len(result["changes"]["created"]) == 3, result
    if kind == "separate":
        assert len(result["separated"]) == 1 and len(result["changes"]["created"]) == 2, result
    if kind == "shade":
        assert all(face.use_smooth for face in target.data.polygons)
    if kind == "mark":
        assert all(edge.use_edge_sharp and edge.use_seam for edge in target.data.edges)
    if kind == "assign_material_slot":
        assert all(face.material_index == 1 for face in target.data.polygons)
    if kind == "flip_normals":
        assert target.data.polygons[0].normal.z > 0.99
    if kind == "recalculate_normals":
        out = dispatch("analyze_geometry", {"name": label}, ctx)
        assert out["closed_oriented"] and math.isclose(out["signed_volume"], 8, abs_tol=1e-5), out
    parts = [target, *(scene.objects[part["name"]] for part in result["separated"])]
    matrix[kind] = {"uv_layers": len(target.data.uv_layers), "color_layers": len(target.data.color_attributes),
                    "tag_domain": target.data.attributes["mcp_tag_cleanup"].domain, "material_slots": len(target.data.materials),
                    "parts": len(parts)}
    for part in parts:
        assert part.data.uv_layers.get("CleanupUV") and part.data.color_attributes.get("CleanupColor")
        assert part.data.attributes["mcp_tag_cleanup"].domain == "POINT"
        assert tuple(part.data.materials) == tuple(source.data.materials)
    blocks = len(bpy.data.objects), len(bpy.data.meshes)
    with patch.object(mesh, "_check_geometry", side_effect=RuntimeError("test injection")):
        try:
            edit(source, [action], label + "_Rollback", allow_data_loss=lossy, retire_source=True)
        except BridgeError as error:
            assert error.code == "OPERATION_ABORTED", error
        else:
            raise AssertionError("Expected rollback " + label)
    assert (len(bpy.data.objects), len(bpy.data.meshes)) == blocks
    assert not source.hide_viewport and mesh_revision(source.data) == before

collision = make("Collision Part 02", square, (), [(0,1,2,3)])
before = len(bpy.data.objects), len(bpy.data.meshes)
try:
    edit(triplet, [step("separate_loose","vertices")], "Collision", retire_source=True)
except BridgeError as error:
    assert error.code == "OBJECT_NAME_CONFLICT"
else:
    raise AssertionError("Expected late collision and rollback")
assert not triplet.hide_viewport and (len(bpy.data.objects), len(bpy.data.meshes)) == before
assert scene.objects.get("Collision") is None and scene.objects.get("Collision Part 01") is None

try:
    edit(double, [step("delete","faces",rhs)], "NeedConsent")
except BridgeError as error:
    assert error.code == "VALIDATION_ERROR"
else:
    raise AssertionError("Expected allow_data_loss guard")
if "--" in sys.argv:
    Path(sys.argv[-1]).write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf-8")
print("PASS: sixteen cleanup cases, sixteen rollback injections, related-object rollback and data loss guard")
