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
