"""Build and measure the A5 fixture without calling preview or connecting a client."""
import json
import os
from pathlib import Path
import sys
import time
import tracemalloc

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(os.environ["H8_A5_PREP_RUN"]).resolve()
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch

assert bpy.app.background and not bpy.data.filepath
scene = bpy.data.scenes.new("H8.0 A5 Fixture")
bpy.context.window.scene = scene

# The omitted face on X=0 is the plane where the mirrored half must join.
outline = [(0, 0), (1.8, 0), (1.8, 0.6), (1.5, 0.6), (1.5, 1.4), (0, 1.4)]
vertices = [(x, y, z) for y in (-0.55, 0.55) for x, z in outline]
count = len(outline)
faces = [tuple(range(count)), tuple(range(2 * count - 1, count - 1, -1))]
faces.extend((j, i, count + i, count + j) for i in range(count - 1) for j in (i + 1,))
data = bpy.data.meshes.new("A5 Half Mesh")
data.from_pydata(vertices, [], faces)
data.update()
half = bpy.data.objects.new("A5 Half", data)
scene.collection.objects.link(half)
origin = bpy.data.objects.new("A5 Mirror Origin", None)
scene.collection.objects.link(origin)

camera_data = bpy.data.cameras.new("A5 Camera")
camera = bpy.data.objects.new("A5 Camera", camera_data)
scene.collection.objects.link(camera)
camera.location = (3.4, -6.4, 3.2)
camera.rotation_euler = (Vector((0, 0, 0.65)) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera_data.type = "ORTHO"
camera_data.ortho_scale = 4.6
scene.camera = camera
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
half.color = (0.25, 0.58, 0.72, 1)

ctx = BridgeContext(str(RUN), str(RUN))
dispatch("add_modifier", {"object_name": half.name, "modifier_type": "mirror",
                          "mirror_object_name": origin.name, "merge": True, "merge_threshold": 0.001}, ctx)
dispatch("add_modifier", {"object_name": half.name, "modifier_type": "bevel", "width": 0.06, "segments": 3}, ctx)

samples = []
for state in ("cold", "warm"):
    tracemalloc.start()
    start = time.monotonic()
    report = dispatch("analyze_geometry", {"name": half.name, "evaluated": True}, ctx)
    elapsed = round((time.monotonic() - start) * 1000, 2)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert report["closed_oriented"] and report["boundary_edges"] == 0
    samples.append({"state": state, "elapsed_ms": elapsed, "python_peak_bytes": peak,
                    "counts": report["counts"], "revision": report["evaluation_revision"]})
assert samples[0]["revision"] == samples[1]["revision"]
assert bpy.ops.wm.save_as_mainfile(filepath=str(RUN / "a5-technical-fixture.blend")) == {"FINISHED"}
(RUN / "a5-technical.json").write_text(json.dumps({"blender": bpy.app.version_string, "closed_oriented": True,
    "stack": [modifier.type for modifier in half.modifiers], "preview_calls": 0, "samples": samples}, indent=2))
