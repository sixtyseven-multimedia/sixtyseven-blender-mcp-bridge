"""Independent deformation oracles, preserved mesh data, and rollback."""
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import mesh
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision, object_revision

assert bpy.app.background and not bpy.data.filepath
scene = bpy.context.scene
context = BridgeContext()


def make(name, points, edges=(), faces=()):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, edges, faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def positions(obj):
    return [tuple(vertex.co) for vertex in obj.data.vertices]


def nearly(actual, expected):
    assert len(actual) == len(expected)
    assert all(math.dist(a, b) < 1e-5 for a, b in zip(actual, expected)), (actual, expected)


def step(kind, **kwargs):
    indices = kwargs.pop("indices", None)
    revision = kwargs.pop("revision", None)
    criterion = {"by": "everything"} if indices is None else {
        "by": "indices", "indices": indices, "mesh_revision": revision}
    return {"step_id": kind, "type": kind, "selection": {"domain": "vertices", "criteria": [criterion]}, **kwargs}


def edit(source, steps, name, **kwargs):
    return dispatch("mesh_deform", {"operation_id": "test", "expected_session_id": "00000000-0000-4000-8000-000000000001", "name": source.name, "new_name": name,
        "expected_mesh_revision": mesh_revision(source.data), "steps": steps, **kwargs}, context)


# A bent L: opposite displacements sum to zero and keep the best-fit plane at z=0.
lpoints = [(0,0,0),(1,0,0),(2,0,0),(2,1,0),(1,1,0),(1,2,0),(0,2,0),(0,1,0)]
lpoints[1], lpoints[7] = (1,0,-.162),(0,1,-.162)
lshape = make("L Probe", lpoints, faces=[tuple(range(8))])
rev = mesh_revision(lshape.data)
raise_step = step("translate", delta=[0,0,.162], indices=[0,4], revision=rev)
bent = edit(lshape,[raise_step],"Bent L")
assert bent["planarity"]["count"] == 1 and abs(bent["planarity"]["max_deviation"]-.162)<1e-6, bent

with patch("blender_chatgpt_bridge.operations.geometry_checks._planarity",
           side_effect=BridgeError("BUDGET_EXCEEDED", "Diagnostic deadline")):
    moved = edit(lshape, [step("translate", delta=[0,0,1])], "Diagnostic timeout")
    assert "planarity" not in moved and moved["warnings"] == ["PLANARITY_SKIPPED"]
    nearly(positions(bpy.data.objects[moved["name"]]), [(x,y,z+1) for x,y,z in lpoints])

chain = make("Chain", [(0, 0, 0), (1, 0, 0), (3, 0, 0)], [(0, 1), (1, 2)])
outline = make("Outline", [(1, 0, 0), (0, 2, 0), (-1, 0, 0), (0, -2, 0)], (), [(0, 1, 2, 3)])
square = make("Plane", [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)], (), [(0, 1, 2, 3)])
tilted = make("Tilted", [(0.1, 0.1, 0.35), (1.1, 0.1, 0.35), (1.1, 1.1, 0.35), (0.1, 1.1, 0.35)],
              (), [(0, 1, 2, 3)])
uv = square.data.uv_layers.new(name="Demo")
for entry, point in zip(uv.uv, [(0, 0), (1, 0), (1, 1), (0, 1)]):
    entry.vector = point
colors = square.data.color_attributes.new(name="Tint", type="FLOAT_COLOR", domain="POINT")
for entry in colors.data:
    entry.color = (0.25, 0.5, 0.75, 1)
tag = square.data.attributes.new(name="h8_tag_probe", type="BOOLEAN", domain="POINT")
tag.data[1].value = True
square.data.materials.append(bpy.data.materials.new("SampleMaterial"))

cases = [
    (chain, step("translate", delta=[0, 2, 0]), [(0, 2, 0), (1, 2, 0), (3, 2, 0)]),
    (chain, step("rotate", pivot="origin", axis=[0, 0, 1], angle_deg=90), [(0, 0, 0), (0, 1, 0), (0, 3, 0)]),
    (chain, step("scale", pivot="bounds_center", factor=[2, 1, 1]), [(-1.5, 0, 0), (0.5, 0, 0), (4.5, 0, 0)]),
    (square, step("shrink_fatten", distance=0.5), [(0, 0, 0.5), (2, 0, 0.5), (2, 2, 0.5), (0, 2, 0.5)]),
    (chain, step("slide", indices=[1], revision=mesh_revision(chain.data), axis=[1, 0, 0], factor=0.5),
     [(0, 0, 0), (2, 0, 0), (3, 0, 0)]),
    (chain, step("smooth", indices=[1], revision=mesh_revision(chain.data), strength=1),
     [(0, 0, 0), (1.5, 0, 0), (3, 0, 0)]),
    (square, step("relax", strength=0.25), [(0.25, 0.25, 0), (1.75, 0.25, 0), (1.75, 1.75, 0), (0.25, 1.75, 0)]),
    (outline, step("circularize", axis=[0, 0, 1]), [(1.5, 0, 0), (0, 1.5, 0), (-1.5, 0, 0), (0, -1.5, 0)]),
    (tilted, step("flatten", pivot="origin", axis=[0, 0, 1]), [(0.1, 0.1, 0), (1.1, 0.1, 0), (1.1, 1.1, 0), (0.1, 1.1, 0)]),
    (chain, step("space_evenly"), [(0, 0, 0), (1.5, 0, 0), (3, 0, 0)]),
    (tilted, step("snap_to", pivot="origin", axis=[0, 0, 1], spacing=0.5),
     [(0, 0, 0.5), (1, 0, 0.5), (1, 1, 0.5), (0, 1, 0.5)]),
]

for source, action, expected in cases:
    before = mesh_revision(source.data), tuple(positions(source))
    label = "Deform_" + action["type"]
    result = edit(source, [action], label)
    variant = scene.objects[result["name"]]
    nearly(positions(variant), expected)
    assert result["steps"][0]["affected"] > 0
    assert result["changes"]["created"] == [label]
    assert (mesh_revision(source.data), tuple(positions(source))) == before
    blocks = len(bpy.data.objects), len(bpy.data.meshes)
    with patch.object(mesh, "_check_geometry", side_effect=RuntimeError("test injection")):
        try:
            edit(source, [action], label + "_Rollback", retire_source=True)
        except BridgeError as error:
            assert error.code == "OPERATION_ABORTED", error
        else:
            raise AssertionError("Expected rollback " + label)
    assert (len(bpy.data.objects), len(bpy.data.meshes)) == blocks
    assert not source.hide_viewport and not source.hide_render
    assert (mesh_revision(source.data), tuple(positions(source))) == before

out = scene.objects["Deform_relax"].data
assert [tuple(uv.vector) for uv in out.uv_layers["Demo"].uv] == [tuple(uv.vector) for uv in square.data.uv_layers["Demo"].uv]
assert [tuple(color.color) for color in out.color_attributes["Tint"].data] == [tuple(color.color) for color in colors.data]
assert [entry.value for entry in out.attributes["h8_tag_probe"].data] == [entry.value for entry in tag.data]
assert out.materials[0] == square.data.materials[0]

a = step("translate", delta=[0, 1, 0], falloff={"center": [0, 0, 0], "radius": 0.75})
b = step("translate", delta=[0, 0, 1])
b.update(step_id="role_step", selection={"domain": "vertices", "criteria": [
    {"by": "role", "role": "affected", "step_id": "translate"}]})
out = scene.objects[edit(chain, [a, b], "MaskAndRole")["name"]]
assert positions(out)[0] == (0, 1, 1)
assert struct.pack("6f", *(sum(positions(out)[1:], ()))) == struct.pack("6f", *(sum(positions(chain)[1:], ())))

chain.location = (10, 0, 0)
chain.scale = (2, 1, 1)
bpy.context.view_layer.update()
action = step("rotate", space="world", pivot="origin", axis=[0, 0, 1], angle_deg=90)
out = scene.objects[edit(chain, [action], "WorldOrigin", expected_object_revision=object_revision(chain))["name"]]
nearly(positions(out), [(0, 0, 0), (0, 2, 0), (0, 6, 0)])
print("PASS: 11 deformation oracles, 11 rollback injections, vertex bit identity, attribute retention, roles and world origin")
