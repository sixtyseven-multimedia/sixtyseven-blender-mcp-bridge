"""Test stack action order, evaluate/apply equivalence and journal rollback."""
import math
from pathlib import Path
import sys
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import manage_modifiers as manage
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision, object_revision

assert bpy.app.background and not bpy.data.filepath
scene = bpy.context.scene
source = scene.objects["Cube"]
ctx = BridgeContext()


def add(name, kind, **settings):
    return dispatch("add_modifier", {"object_name": source.name, "modifier_name": name,
        "modifier_type": kind, **settings}, ctx)


def invoke(actions, **settings):
    return dispatch("manage_modifiers", {"name": source.name, "actions": actions,
        "operation_id":"test-manage", "expected_session_id":"00000000-0000-4000-8000-000000000001",
        "expected_object_revision": object_revision(source), **settings}, ctx)


add("Repeat", "array", count=3, relative_offset=[2,0,0])
add("Triangles", "triangulate")
add("Corners", "weighted_normal")
bpy.context.view_layer.update()
base_mesh = mesh_revision(source.data)
all_data = len(bpy.data.meshes), len(bpy.data.objects)
result = invoke([{"type":"move", "modifier_name":"Triangles", "index":0},
                 {"type":"replace", "modifier_name":"Repeat", "definition":{"modifier_type":"array",
                     "count":2, "relative_offset":[2,0,0]}},
                 {"type":"enable","modifier_name":"Corners","enabled":False}])
assert [mod.name for mod in source.modifiers] == ["Triangles","Repeat","Corners"]
assert source.modifiers["Repeat"].count == 2 and not source.modifiers["Corners"].show_viewport
assert result["changes"]["modified"] == [source.name]
assert (len(bpy.data.meshes), len(bpy.data.objects)) == all_data and mesh_revision(source.data) == base_mesh

orig = object_revision(source)
try:
    invoke([{"type":"remove","modifier_name":"Triangles"}, {"type":"move","modifier_name":"missing","index":0}])
except BridgeError as error:
    assert error.code == "VALIDATION_ERROR" and error.details["failed_step"] == 1, error
else:
    raise AssertionError("Expected failed step and rollback")
assert object_revision(source) == orig and (len(bpy.data.meshes), len(bpy.data.objects)) == all_data

with patch.object(manage, "describe_modifiers", side_effect=RuntimeError("test injection")):
    try:
        invoke([{"type":"remove","modifier_name":"Corners"}])
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected failure during publication")
assert object_revision(source) == orig and (len(bpy.data.meshes), len(bpy.data.objects)) == all_data

before = dispatch("evaluate_mesh", {"name": source.name}, ctx)
applied = invoke([{"type":"apply","through_modifier":"Repeat"}],
                 expected_mesh_revision=base_mesh, new_name="PrefixApplied")
ghost = scene.objects[applied["name"]]
assert applied["changes"]["created"] == ["PrefixApplied"]
assert [m.name for m in ghost.modifiers] == ["Corners"] and not ghost.modifiers[0].show_viewport
assert object_revision(source) == orig
after = dispatch("get_mesh", {"name": ghost.name, "domain":"vertices"}, ctx)
assert before["counts"] == after["counts"] == {"vertices":16,"edges":36,"faces":24}, (before["counts"],after["counts"])
assert [row["value"] for row in before["elements"]] == [row["value"] for row in after["elements"]]
stats = dispatch("analyze_geometry", {"name": ghost.name}, ctx)
assert stats["closed_oriented"] and math.isclose(stats["signed_volume"],16,abs_tol=1e-5), stats
removed = invoke([{"type":"remove","modifier_name":"Corners"}])
assert [modifier.name for modifier in source.modifiers] == ["Triangles", "Repeat"]
assert removed["changes"]["modified"] == [source.name]
retired = invoke([{"type":"apply","through_modifier":"Repeat"}],
                 expected_mesh_revision=base_mesh, new_name="Retired", retire_source=True)
assert retired["changes"]["hidden"] == [source.name] and source.hide_viewport and source.hide_render
print("PASS: move, enable, remove, replace, evaluate/apply equivalence and staged/committed rollback")
