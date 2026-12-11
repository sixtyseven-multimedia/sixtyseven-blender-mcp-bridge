"""Verify optional Boolean solver and modifier-readback extensions."""
import math
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch

assert bpy.app.background and not bpy.data.filepath
scene = bpy.context.scene
first = scene.objects["Cube"]
second = first.copy()
second.name = "Operand"
second.data = first.data.copy()
scene.collection.objects.link(second)
second.location = (1, 0.4, 0.2)
bpy.context.view_layer.update()
context = BridgeContext()
read = lambda name: dispatch("analyze_geometry", {"name": name}, context)

if "--" not in sys.argv:
    for solver in (None, "EXACT", "FLOAT", "MANIFOLD"):
        label = "Bool" + (solver or "Legacy")
        args = {"name": first.name, "operand_name": second.name, "new_name": label, "operation": "union",
                "expected_revision": read(first.name)["revision"], "operand_revision": read(second.name)["revision"]}
        if solver is not None:
            args["solver"] = solver
        dispatch("boolean", args, context)
        stats = read(label)
        assert stats["closed_oriented"] and math.isclose(stats["signed_volume"], 13.12, abs_tol=1e-5), (solver, stats)

mirror = first.modifiers.new("Mirror", "MIRROR")
mirror.use_axis = [True, False, True]
unknown = first.modifiers.new("Read only type", "DECIMATE")
unknown.show_viewport = False
legacy = dispatch("get_object", {"name": first.name}, context)
assert "object_revision" not in legacy and "supported" not in legacy["modifiers"][0]
summary = dispatch("get_object", {"name": first.name, "modifiers": "summary"}, context)
assert [item["supported"] for item in summary["modifiers"]] == [True, False] and summary["object_revision"]
full = dispatch("get_object", {"name": first.name, "modifiers": "full"}, context)
assert full["modifiers"][0]["parameters"]["use_axis"] == [True, False, True]
assert "parameters" not in full["modifiers"][1]
print("PASS: bounded modifier summary/full readback")
if "--" not in sys.argv:
    print("PASS: original Boolean and all solver choices")

# A bevelled cube has large panels separated by narrow bevel faces. Weighted
# normals must alter smooth corner normals without altering evaluated topology.
weighted = first.copy()
weighted.name = "HardSurface"
weighted.data = first.data.copy()
scene.collection.objects.link(weighted)
weighted.modifiers.clear()
bevel = weighted.modifiers.new("Edge break", "BEVEL")
bevel.width = 0.1
bevel.segments = 2
for polygon in weighted.data.polygons:
    polygon.use_smooth = True

def evaluated_snapshot():
    graph = bpy.context.evaluated_depsgraph_get()
    proxy = weighted.evaluated_get(graph)
    data = proxy.to_mesh()
    try:
        return (len(data.vertices), len(data.polygons), [tuple(normal.vector) for normal in data.corner_normals])
    finally:
        proxy.to_mesh_clear()

before = evaluated_snapshot()
base = read(weighted.name)["revision"]
result = dispatch("add_modifier", {"object_name": weighted.name, "modifier_type": "weighted_normal"}, context)
assert result["changes"]["modified"] == [weighted.name], result
assert weighted.modifiers[-1].type == "WEIGHTED_NORMAL"
after = evaluated_snapshot()
assert before[:2] == after[:2] == (8 * 7, 6 + 12 * 2 + 8 * 3), (before[:2], after[:2])
assert any(math.dist(a, b) > 0.05 for a, b in zip(before[2], after[2]))
assert read(weighted.name)["revision"] == base
stats = dispatch("analyze_geometry", {"name": weighted.name, "evaluated": True}, context)
assert stats["closed_oriented"], stats
print("PASS: weighted normal changes corner normals while preserving topology")

# Evaluate the supported variants on analytically countable test solids.
array_source = bpy.data.objects.new("ArraySource", first.data.copy())
scene.collection.objects.link(array_source)
result = dispatch("add_modifier", {"object_name": "ArraySource", "modifier_type": "array", "count": 3,
                                   "relative_offset": [2, 0, 0]}, context)
assert result["changes"]["modified"] == ["ArraySource"] and result["parameters"]["count"] == 3
stats = dispatch("analyze_geometry", {"name": "ArraySource", "evaluated": True}, context)
assert stats["closed_oriented"] and math.isclose(stats["signed_volume"], 24, abs_tol=1e-5), stats

tri_source = bpy.data.objects.new("TriangulateSource", first.data.copy())
scene.collection.objects.link(tri_source)
dispatch("add_modifier", {"object_name": tri_source.name, "modifier_type": "triangulate"}, context)
before = dispatch("analyze_geometry", {"name": tri_source.name}, context)
after = dispatch("analyze_geometry", {"name": tri_source.name, "evaluated": True}, context)
assert before["counts"]["faces"] == 6 and after["counts"]["faces"] == 12, (before, after)

weld_data = bpy.data.meshes.new("WeldSource")
weld_data.from_pydata([(0, 0, 0), (0.01, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 2, 3)])
weld_data.update()
weld_source = bpy.data.objects.new("WeldSource", weld_data)
scene.collection.objects.link(weld_source)
dispatch("add_modifier", {"object_name": weld_source.name, "modifier_type": "weld", "merge_threshold": 0.05}, context)
stats = dispatch("analyze_geometry", {"name": weld_source.name, "evaluated": True}, context)
assert stats["counts"]["vertices"] == 3 and stats["counts"]["faces"] == 1, stats

bool_source = bpy.data.objects.new("BooleanSource", first.data.copy())
scene.collection.objects.link(bool_source)
result = dispatch("add_modifier", {"object_name": bool_source.name, "modifier_type": "boolean",
                                   "operation": "union", "operand_name": second.name, "solver": "MANIFOLD"}, context)
assert result["parameters"] == {"solver": "MANIFOLD", "operation": "UNION", "operand_name": second.name}, result
proxy = bool_source.evaluated_get(bpy.context.evaluated_depsgraph_get())
data = proxy.to_mesh()
try:
    from blender_chatgpt_bridge.operations.forms import _diagnostic
    stats = _diagnostic(data)
    assert stats["closed_oriented"] and math.isclose(stats["signed_volume"], 13.12, abs_tol=1e-5), stats
finally:
    proxy.to_mesh_clear()

from blender_chatgpt_bridge.protocol import BridgeError
from unittest.mock import patch
from blender_chatgpt_bridge import geometry_common
try:
    with patch.object(geometry_common, "preflight_evaluation", side_effect=BridgeError("BUDGET_EXCEEDED", "Test injection.")):
        dispatch("add_modifier", {"object_name": array_source.name, "modifier_type": "triangulate"}, context)
except BridgeError as error:
    assert error.code == "BUDGET_EXCEEDED"
else:
    raise AssertionError("Expected failed candidate")
assert len(array_source.modifiers) == 1
print("PASS: array, weld, triangulate and Boolean modifier, with budget rollback")

# The extended legacy variants retain their defaults when no new field is supplied.
extended = bpy.data.objects.new("ExtendedBevel", first.data.copy())
scene.collection.objects.link(extended)
result = dispatch("add_modifier", {"object_name": extended.name, "modifier_type": "bevel", "width": 0.1,
    "segments": 2, "affect": "edges", "offset_type": "offset", "angle_limit_deg": 45, "clamp_overlap": True,
    "loop_slide": True, "miter_outer": "patch", "miter_inner": "arc", "spread": 0.2, "mark_sharp": True,
    "intersection_method": "cutoff", "harden_normals": True, "face_strength": "new", "material_slot": -1,
    "profile_points": [[0.7, 0.3], [0.35, 0.8]]}, context)
values = result["parameters"]
assert values["profile_type"] == "CUSTOM" and len(values["profile_points"]) == 4, values
assert values["affect"] == "EDGES" and values["mark_sharp"] and values["face_strength_mode"] == "FSTR_NEW", values
assert dispatch("analyze_geometry", {"name": extended.name, "evaluated": True}, context)["closed_oriented"]
for modifier_type, settings, expected in (
    ("subdivision_surface", {"use_creases": False, "boundary_smooth": "all"}, {"use_creases": False, "boundary_smooth": "ALL"}),
    ("solidify", {"even_offset": True, "fill_rim": False, "thickness_clamp": 0.1,
                  "material_offset": 1, "rim_material_offset": -1},
     {"use_even_offset": True, "use_rim": False, "material_offset": 1, "material_offset_rim": -1}),
    ("mirror", {"bisect_axis": [True, False, False], "flip_axis": [True, False, False], "clipping": True},
     {"use_bisect_axis": [True, False, False], "use_bisect_flip_axis": [True, False, False], "use_clip": True}),
    ("bevel", {"offset_type": "percent", "width_pct": 12, "profile_shape": 0.65},
     {"offset_type": "PERCENT", "width_pct": 12.0}),
):
    candidate = bpy.data.objects.new(modifier_type + "Extended", first.data.copy())
    scene.collection.objects.link(candidate)
    out = dispatch("add_modifier", {"object_name": candidate.name, "modifier_type": modifier_type, **settings}, context)
    for field, value in expected.items():
        assert out["parameters"][field] == value, (field, out)
print("PASS: optional Bevel, Subdivision, Solidify and Mirror attributes")
