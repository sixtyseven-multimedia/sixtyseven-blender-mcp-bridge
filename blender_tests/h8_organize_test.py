"""Verify journaled organization in an isolated Blender session."""
import json
from pathlib import Path
from time import perf_counter
import sys
from unittest.mock import patch
from uuid import uuid4

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import organize
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision, object_revision

assert bpy.app.background and not bpy.data.filepath
scene = bpy.context.scene
first = scene.objects["Cube"]
second = first.copy()
second.name = "Second"
second.data = first.data.copy()
scene.collection.objects.link(second)
second.location.x = 5
bpy.context.view_layer.update()
session = str(uuid4())


def ref(obj):
    return {"name": obj.name, "expected_object_revision": object_revision(obj)}


def call(kind, **fields):
    return dispatch("organize_objects", {"operation_id": uuid4().hex, "expected_session_id": session,
                                         "action": {"type": kind, **fields}}, BridgeContext())


def matrix(obj):
    return tuple(tuple(round(float(value), 6) for value in row) for row in obj.matrix_world)


def reject(code, kind, **fields):
    try:
        call(kind, **fields)
    except BridgeError as error:
        assert error.code == code, (error.code, str(error), error.details)
        return error
    raise AssertionError(f"Expected {code}")


before = matrix(second)
with patch.object(organize.Journal, "note_change",
                  side_effect=BridgeError("OPERATION_ABORTED", "Test failure after parenting.", status=409)):
    error = reject("OPERATION_ABORTED", "set_parent", object=ref(second), parent=ref(first))
    assert error.details["recovery"] == "rolled_back"
assert matrix(second) == before and second.parent is None
call("set_parent", object=ref(second), parent=ref(first))
assert matrix(second) == before and second.parent == first
reject("GEOMETRY_REJECTED", "set_parent", object=ref(first), parent=ref(second))
call("clear_parent", object=ref(second))
assert second.parent is None and matrix(second) == before

assert call("create_collection", name="Staging")["changes"]["created"] == ["Staging"]
call("create_collection", name="Nested", parent_collection="Staging")
call("link_collection", object=ref(second), collection="Nested")
assert "Nested" in {item.name for item in second.users_collection}
call("move_collection", object=ref(second), collection="Staging")
assert {item.name for item in second.users_collection} == {"Staging"}
call("instance", name="Staged-instance", collection="Staging", location=[0, 0, 5])
assert scene.objects["Staged-instance"].instance_collection == bpy.data.collections["Staging"]
assert call("delete_empty_collection", collection="Nested")["changes"]["deleted"] == ["Nested"]
assert bpy.data.collections.get("Nested") is None
reject("GEOMETRY_REJECTED", "delete_empty_collection", collection="Staging")

first.data.materials.clear()
second.data.materials.clear()
material_a = bpy.data.materials.new("Join A")
material_b = bpy.data.materials.new("Join B")
first.data.materials.append(material_a)
second.data.materials.append(material_b)
first.data.uv_layers[0].uv[0].vector = (0.25, 0.5)
second.data.uv_layers[0].uv[0].vector = (0.5, 0.25)
before_meshes = (mesh_revision(first.data), mesh_revision(second.data))
result = call("join", sources=[ref(first), ref(second)], new_name="Joined", retire_source=True)
joined = scene.objects[result["name"]]
assert len(joined.data.vertices) == 16 and len(joined.data.polygons) == 12
assert set(joined.data.materials) == {material_a, material_b}
assert {face.material_index for face in joined.data.polygons} == {0, 1}
uv_values = {tuple(value.vector) for value in joined.data.uv_layers[0].uv}
assert {(0.25, 0.5), (0.5, 0.25)} <= uv_values
assert {first.name, second.name} == set(result["changes"]["hidden"])
assert first.hide_render and second.hide_render and not joined.hide_render
assert before_meshes == (mesh_revision(first.data), mesh_revision(second.data))
print("PASS: parenting and rollback, collection move/link/instance/delete, safe mesh join and material slots")


if "--" in sys.argv:
    import numpy as np

    def grid(name, rows):
        y, x = np.indices((rows + 1, rows + 1))
        verts = np.stack((x, y, np.zeros_like(x)), axis=-1).reshape(-1, 3)
        idx = np.arange((rows + 1) ** 2).reshape(rows + 1, rows + 1)
        quads = np.stack((idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]), axis=-1).reshape(-1, 4)
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts.tolist(), [], quads.tolist())
        data.update()
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        return obj

    a, b = grid("A", 220), grid("B", 220)
    b.location.z = 2
    bpy.context.view_layer.update()
    refs = [ref(a), ref(b)]
    start = perf_counter()
    joined = call("join", sources=refs, new_name="Dense join")
    duration = perf_counter() - start
    data = scene.objects[joined["name"]].data
    assert len(data.polygons) == 96800 and duration < 9
    output = Path(sys.argv[sys.argv.index("--") + 1])
    output.write_text(json.dumps({"input_faces": 96800, "vertices": len(data.vertices),
                                  "seconds": duration}, indent=2) + "\n", encoding="utf-8")
