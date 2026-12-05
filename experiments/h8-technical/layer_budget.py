"""V3/V4 witnesses: actual layer readback and measured cold/warm bounds."""
import json
import os
from pathlib import Path
import sys
import time
import tracemalloc

import bmesh
import bpy

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(os.environ["H8_BUDGET_RUN"])
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision

assert bpy.app.background and not bpy.data.filepath
ctx = BridgeContext(str(RUN), str(RUN))
fixture = bpy.data.objects["Cube"]
mesh = fixture.data
for face in mesh.polygons:
    face.use_smooth = True
material = bpy.data.materials.new("H8 Slot Witness")
mesh.materials.append(material)
fixture.vertex_groups.new(name="H8 Weights").add([0, 1], 0.6, "REPLACE")
uv = mesh.uv_layers.new(name="H8 UV")
for index, loop in enumerate(uv.uv):
    loop.vector = ((index % 4) / 4, (index % 6) / 6)
flag = mesh.attributes.new("mcp_tag_witness", "BOOLEAN", "POINT")
flag.data[0].value = True
mesh.normals_split_custom_set([(0, 0, 1) for _ in mesh.loops])


def layers(mesh):
    return {
        "uv": [list(value.vector) for value in mesh.uv_layers["H8 UV"].uv]
            if mesh.uv_layers.get("H8 UV") else None,
        "normals": [list(normal.vector) for normal in mesh.corner_normals] if mesh.has_custom_normals else None,
        "weights": [sorted((entry.group, entry.weight) for entry in vertex.groups) for vertex in mesh.vertices],
        "slots": [material.name if material else None for material in mesh.materials],
        "tag": [bool(item.value) for item in mesh.attributes["mcp_tag_witness"].data]
            if mesh.attributes.get("mcp_tag_witness") else None,
    }


source = layers(mesh)
copied = mesh.copy()
bm = bmesh.new()
try:
    bm.from_mesh(copied)
    bm.to_mesh(copied)
finally:
    bm.free()
bpy.context.view_layer.update()
evaluated = bpy.data.meshes.new_from_object(
    fixture.evaluated_get(bpy.context.evaluated_depsgraph_get()), preserve_all_data_layers=True,
    depsgraph=bpy.context.evaluated_depsgraph_get(),
)
matrix = {name: {key: value == source[key] for key, value in layers(result).items()}
          for name, result in (("bmesh_roundtrip", copied), ("evaluated_all_layers", evaluated))}
assert matrix["evaluated_all_layers"]["uv"] and matrix["evaluated_all_layers"]["tag"]

def measure(label, function):
    tracemalloc.start()
    start = time.perf_counter()
    try:
        try:
            result = function()
            outcome = "ok"
        except BridgeError as error:
            result = None
            outcome = error.code
        return {"case": label, "outcome": outcome,
                "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
                "python_peak_bytes": tracemalloc.get_traced_memory()[1]}, result
    finally:
        tracemalloc.stop()


def call(tool, **args):
    return dispatch(tool, args, ctx)


samples = []
for state in ("cold", "warm"):
    sample, hash_value = measure("attribute_revision_" + state, lambda: mesh_revision(mesh))
    assert hash_value
    samples.append(sample)
for name, offset in (("Dense A", [0, 0, 0]), ("Dense B", [0.11, 0.17, 0.23])):
    call("create_primitive", primitive_type="uv_sphere", name=name, location=offset, segments=16, ring_count=8)
a = call("analyze_geometry", name="Dense A")
b = call("analyze_geometry", name="Dense B")
sample, _ = measure("overlapping_exact_boolean", lambda: call(
    "boolean", name="Dense A", operand_name="Dense B", new_name="Dense Union", operation="union",
    expected_revision=a["revision"], operand_revision=b["revision"]))
samples.append(sample)

call("create_mesh", name="Open Boolean", vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]])
open_revision = call("analyze_geometry", name="Open Boolean")["revision"]
sample, _ = measure("invalid_boolean", lambda: call(
    "boolean", name="Dense A", operand_name="Open Boolean", new_name="Must Not Publish", operation="union",
    expected_revision=a["revision"], operand_revision=open_revision))
assert sample["outcome"] != "ok" and not bpy.data.objects.get("Must Not Publish")
samples.append(sample)

sphere = bpy.data.objects["Dense A"]
for i in range(4):
    mod = sphere.modifiers.new(f"Expansion {i}", "SUBSURF")
    mod.levels = 3
sample, _ = measure("oversized_stack", lambda: call("evaluate_mesh", name=sphere.name))
assert sample["outcome"] == "BUDGET_EXCEEDED"
samples.append(sample)
(RUN / "v3-v4.json").write_text(json.dumps({"blender": bpy.app.version_string, "layer_matrix": matrix,
                                          "measurements": samples}, indent=2))
