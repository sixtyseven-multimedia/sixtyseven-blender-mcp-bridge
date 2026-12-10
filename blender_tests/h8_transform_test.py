"""Analytical transform, source children, and transactional rollback."""
from math import pi
from pathlib import Path
import sys
from unittest.mock import patch

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import mesh
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision, object_revision

assert bpy.app.background and not bpy.data.filepath
scene = bpy.context.scene
source = scene.objects["Cube"]
source.location = (3, 5, 2)
source.rotation_euler.z = pi / 2
source.scale = (-2, 1, 0.5)
camera = scene.objects["Camera"]
camera.parent = source
parent = bpy.data.objects.new("Parent", None)
scene.collection.objects.link(parent)
parent.location = (7, 0, 0)
parent.scale = (1, 2, 1)
source.parent = parent
bpy.context.view_layer.update()
ctx = BridgeContext()


def positions(obj):
    return [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]


def near(a, b):
    return (Vector(a) - Vector(b)).length < 1e-5


def call(label, **settings):
    return dispatch("apply_transform", {"name": source.name, "new_name": label,
        "expected_mesh_revision": mesh_revision(source.data), "expected_object_revision": object_revision(source),
        "operation_id": label, "expected_session_id": "00000000-0000-4000-8000-000000000001",
        **settings}, ctx)


base = object_revision(source), tuple(map(tuple, positions(source))), camera.matrix_world.copy()
result = call("Bake", apply_location=True, apply_rotation=True, apply_scale=True)
target = scene.objects[result["name"]]
assert result["changes"]["created"] == ["Bake"] and result["orientation_corrected"]
assert target.matrix_basis.is_identity and target.parent == parent
assert all(near(a, b) for a, b in zip(base[1], positions(target)))
stats = dispatch("analyze_geometry", {"name": "Bake"}, ctx)
assert abs(stats["signed_volume"] - 8) < 1e-5 and stats["closed_oriented"], stats

partial = scene.objects[call("BakeRotation", apply_rotation=True)["name"]]
assert near(partial.scale, source.scale) and near(partial.location, source.location)
assert all(near(a, b) for a, b in zip(base[1], positions(partial)))
point = [1, 2, 3]
pivot = scene.objects[call("WorldPoint", origin_mode="point", origin_point=point)["name"]]
assert near(pivot.matrix_world.translation, point)
assert all(near(a, b) for a, b in zip(base[1], positions(pivot)))
assert (object_revision(source), tuple(map(tuple, positions(source))), camera.matrix_world.copy()) == base

initial = len(bpy.data.meshes), len(bpy.data.objects)
with patch.object(mesh, "_check_geometry", side_effect=RuntimeError("test injection")):
    try:
        call("Rollback", apply_rotation=True)
    except BridgeError as error:
        assert error.code == "OPERATION_ABORTED"
    else:
        raise AssertionError("Expected rollback")
assert (len(bpy.data.meshes), len(bpy.data.objects)) == initial

retired = call("Retire", apply_scale=True, retire_source=True)
assert retired["changes"]["hidden"] == [source.name] and source.hide_viewport and source.hide_render

collision = bpy.data.objects.new("Shared", source.data)
scene.collection.objects.link(collision)
try:
    call("SharedRejected", apply_location=True)
except BridgeError as error:
    assert error.code == "GEOMETRY_REJECTED"
else:
    raise AssertionError("Expected shared data rejection")
assert scene.objects.get("SharedRejected") is None
print("PASS: reflected world geometry, positive signed volume, world origin, preserved children, rollback and shared mesh rejection")
