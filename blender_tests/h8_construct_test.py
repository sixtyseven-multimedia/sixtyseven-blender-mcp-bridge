"""Analytical construction checks on closed solids, isolated faces and wire profiles."""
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
cube = scene.objects["Cube"]
square = [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]
ring = [(0, 1), (1, 2), (2, 3), (3, 0)]


def make(name, points, edges=(), faces=()):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, edges, faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    return obj


def step(kind, domain, criterion=None, **options):
    return {"type": kind, "step_id": kind,
            "selection": {"domain": domain, "criteria": [criterion or {"by": "everything"}]}, **options}


def edit(obj, steps, label, **extra):
    return dispatch("mesh_construct", {"operation_id": "test", "expected_session_id": "00000000-0000-4000-8000-000000000001", "name": obj.name, "new_name": label, "steps": steps,
        "expected_mesh_revision": mesh_revision(obj.data), **extra}, ctx)


def sizes(data):
    return tuple(map(len, (data.vertices, data.edges, data.polygons)))


panel = make("Panel", square, (), [(0, 1, 2, 3)])
wire = make("Wire", square, ring)
wire_pair = make("WirePair", square + [(x, y, 2) for x, y, _ in square],
                 ring + [(a + 4, b + 4) for a, b in ring])
strip = make("Strip", [(-1,-1,0),(0,-1,0),(1,-1,0),(-1,1,0),(0,1,0),(1,1,0)],
             (), [(0,1,4,3),(1,2,5,4)])
lathe = make("Lathe", [(1,0,0),(1,0,1)], [(0,1)])
open_cube = make("OpenCube", [tuple(v.co) for v in cube.data.vertices], (),
                 [tuple(f.vertices) for f in cube.data.polygons if f.normal.z < 0.5])
bpy.context.view_layer.update()
for index in range(len(strip.data.edges)):
    selection = {"domain": "edges", "criteria": [{"by": "ring", "seed": index}]}
    result = dispatch("select_elements", {"name": strip.name, "selection": selection}, ctx)
    if result["count"] == 3:
        seed = index
        break
else:
    raise AssertionError("Fixture has no three-edge strip ring")

top = {"by": "direction", "axis": "+z", "within_deg": 1}
border = {"by": "boundary"}
cases = [
    (cube, step("extrude", "faces", top, delta=[0,0,1]), (12,20,10)),
    (panel, step("inset", "faces", thickness=0.25), (8,12,5)),
    (panel, step("subdivide", "edges"), (9,12,4)),
    (strip, step("loop_cut", "edges", {"by":"ring", "seed":seed}), (9,12,4)),
    (panel, step("offset_loops", "edges", border, thickness=0.25), (8,12,5)),
    (cube, step("bisect", "faces", plane_point=[0,0,0], plane_normal=[0,0,1]), (12,20,10)),
    (lathe, step("spin", "edges", center=[0,0,0], axis=[0,0,1], angle_deg=90, segments=2), (6,7,2)),
    (wire_pair, step("bridge", "edges"), (8,12,4)),
    (wire, step("fill", "edges"), (4,4,1)),
    (wire, step("grid_fill", "edges"), (4,4,1)),
    (open_cube, step("fill_holes", "edges", border), (8,12,6)),
    (panel, step("duplicate", "faces", delta=[0,0,2]), (8,8,2)),
    (panel, step("mirror", "faces", axis="x", origin=2), (8,8,2)),
]
matrix = {}
for obj in {source for source, _, _ in cases}:
    data = obj.data
    data.materials.append(bpy.data.materials.new("Material " + obj.name))
    color = data.color_attributes.new(name="ConstructionColor", type="FLOAT_COLOR", domain="POINT")
    for item in color.data:
        item.color = (0.25, 0.5, 0.75, 1)
    tag = data.attributes.new(name="mcp_tag_construction", type="BOOLEAN", domain="POINT")
    tag.data[0].value = True
    if data.polygons:
        uv = data.uv_layers.new(name="ConstructionUV")
        for item, loop in zip(uv.uv, data.loops):
            coords = data.vertices[loop.vertex_index].co
            item.vector = (coords.x, coords.y)
for source, action, expected in cases:
    original = mesh_revision(source.data)
    name = "Construct_" + action["type"]
    print("Checking", name, flush=True)
    result = edit(source, [action], name)
    target = scene.objects[result["name"]]
    assert sizes(target.data) == expected, (action["type"], sizes(target.data), expected)
    roles = result["steps"][0]["roles"]
    if action["type"] == "extrude":
        assert (roles["cap"], roles["side"], roles["rim_edges"]) == (1, 4, 4), roles
    if action["type"] == "inset":
        assert roles["inner"] == 1 and roles["ring"] == 4, roles
    if action["type"] in {"subdivide", "loop_cut"}:
        assert roles["new_edges"] > 0 and roles["new_vertices"] > 0, roles
    if action["type"] in {"fill", "grid_fill", "bridge", "spin"}:
        assert roles["new_faces"] == expected[2], roles
    if action["type"] == "spin":
        assert roles["end"] == 1, roles
    assert mesh_revision(source.data) == original and result["changes"]["created"] == [name]
    counters = {
        "uv": {"source": len(source.data.uv_layers), "variant": len(target.data.uv_layers)},
        "color": {"source": len(source.data.color_attributes), "variant": len(target.data.color_attributes)},
        "tag": {"source": 1, "variant": int(target.data.attributes.get("mcp_tag_construction") is not None)},
        "material": {"source": len(source.data.materials), "variant": len(target.data.materials)},
    }
    assert all(value["source"] == value["variant"] for value in counters.values()), (name, counters)
    assert source.data.materials[0] == target.data.materials[0]
    assert any(tuple(item.color) == (0.25, 0.5, 0.75, 1)
               for item in target.data.color_attributes["ConstructionColor"].data)
    matrix[action["type"]] = counters
    blocks = len(bpy.data.objects), len(bpy.data.meshes)
    with patch.object(mesh, "_check_geometry", side_effect=RuntimeError("test injection")):
        try:
            edit(source, [action], name + "_Rollback", retire_source=True)
        except BridgeError as error:
            assert error.code == "OPERATION_ABORTED", error
        else:
            raise AssertionError("Expected rollback " + name)
    assert (len(bpy.data.objects), len(bpy.data.meshes)) == blocks
    assert not source.hide_viewport and mesh_revision(source.data) == original

cap = {"by": "role", "step_id": "extrude", "role": "cap"}
extrusion = step("extrude", "faces", top, delta=[0,0,1], tag_result=[{"role":"cap","tag":"hood"}])
inset = step("inset", "faces", cap, thickness=0.25)
result = edit(cube, [extrusion, inset], "ConstructBatch")
assert result["steps"][0]["roles"]["cap"] == 1
assert result["steps"][1]["selected"] == 1
assert scene.objects["ConstructBatch"].data.attributes["mcp_tag_hood"].domain == "FACE"
out = dispatch("analyze_geometry", {"name": "ConstructBatch"}, ctx)
assert out["closed_oriented"] and math.isclose(out["signed_volume"], 12, abs_tol=1e-5), out
if "--" in sys.argv:
    Path(sys.argv[-1]).write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf-8")
print("PASS: thirteen construction cases, thirteen rollback injections, role-dependent batch and analytic volume")
