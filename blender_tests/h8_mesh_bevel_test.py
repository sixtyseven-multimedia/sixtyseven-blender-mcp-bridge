"""Analytical Bevel checks, temporary modifier cleanup and rollback."""
import math
from pathlib import Path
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
source = scene.objects["Cube"]
ctx = BridgeContext()


def call(label, **settings):
    selection = settings.pop("selection", {"domain":"edges","criteria":[{"by":"everything"}]})
    return dispatch("mesh_bevel", {"name": source.name, "new_name": label,
        "operation_id": label, "expected_session_id": "00000000-0000-4000-8000-000000000001",
        "expected_mesh_revision": mesh_revision(source.data),
        "selection": selection, **settings}, ctx)


base = mesh_revision(source.data)
counts = len(bpy.data.objects), len(bpy.data.meshes)
out = call("Standard", width=0.2, tag_result=[{"role":"new_faces","tag":"beveled"},{"role":"boundary_edges","tag":"bevel_edge"}])
assert out["backend"] == "bmesh" and out["selected"] == 12, out
result = scene.objects["Standard"]
assert len(result.data.polygons) == 26 and len(result.data.vertices) == 24
assert result.data.attributes["mcp_tag_beveled"].domain == "FACE"
assert sum(row.value for row in result.data.attributes["mcp_tag_beveled"].data) == out["roles"]["new_faces"]

assert result.data.attributes["mcp_tag_bevel_edge"].domain == "EDGE"
assert sum(row.value for row in result.data.attributes["mcp_tag_bevel_edge"].data) == 24

one = {"domain":"edges","criteria":[{"by":"indices","indices":[0],"mesh_revision":base}]}
out = call("Single", width=0.2, **{"selection":one})
diagnostic = dispatch("analyze_geometry", {"name":"Single"}, ctx)
assert diagnostic["closed_oriented"] and math.isclose(diagnostic["signed_volume"],7.96,abs_tol=1e-5), diagnostic
assert len(scene.objects["Single"].data.polygons) == 7

out = call("Custom", width=0.18, segments=4, profile_points=[[0.7,0.2],[0.37,0.72]])
custom = scene.objects["Custom"]
assert out["backend"] == "evaluated_modifier" and custom.data.attributes.get("mcp_bevel_filter") is None
assert len(custom.data.polygons) > 26 and not custom.modifiers
assert (len(bpy.data.objects), len(bpy.data.meshes)) == (counts[0]+3,counts[1]+3)
assert mesh_revision(source.data) == base

weights = source.data.attributes.new("bevel_weight_edge", "FLOAT", "EDGE")
weights.data[0].value = 0.5
out = call("Weighted", limit_method="weight", width=0.2)
assert out["selected"] == 1
diagnostic = dispatch("analyze_geometry", {"name":"Weighted"}, ctx)
assert diagnostic["closed_oriented"] and math.isclose(diagnostic["signed_volume"],7.99,abs_tol=1e-5), diagnostic
assert source.data.attributes["bevel_weight_edge"].data[0].value == 0.5

before = len(bpy.data.objects), len(bpy.data.meshes), mesh_revision(source.data)
with patch.object(mesh, "_check_geometry", side_effect=RuntimeError("test injection")):
    try:
        call("Rollback", width=0.18, segments=4, profile_points=[[0.7,0.2],[0.37,0.72]])
    except BridgeError as error:
        assert error.code == "OPERATION_ABORTED"
    else:
        raise AssertionError("Expected rollback")
assert (len(bpy.data.objects), len(bpy.data.meshes), mesh_revision(source.data)) == before
assert not source.hide_viewport and not source.hide_render
print("PASS: bevel topology, analytic single edge, weighted edge, custom profile and rollback")
