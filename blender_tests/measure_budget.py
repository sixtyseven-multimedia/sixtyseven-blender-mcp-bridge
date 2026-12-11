"""Measure main-thread dispatch in isolated Blender and verify read-only state."""
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch, is_mutating
from blender_chatgpt_bridge.protocol import BridgeError

source, output = map(Path, sys.argv[sys.argv.index("--") + 1:])
assert bpy.app.background and not bpy.data.filepath
initial_hash = hashlib.file_digest(source.open("rb"), "sha256").hexdigest()
bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
assert not is_mutating("measure")

def fingerprint():
    digest = hashlib.sha256()
    for obj in sorted(bpy.data.objects, key=lambda item: item.name):
        digest.update(repr((obj.name, obj.type, obj.mode, obj.select_get(), tuple(map(tuple, obj.matrix_world)))).encode())
        if obj.type == "MESH":
            for collection, field, width, dtype in ((obj.data.vertices, "co", 3, np.float32),
                                                     (obj.data.edges, "vertices", 2, np.int32),
                                                     (obj.data.loops, "vertex_index", 1, np.int32)):
                values = np.empty(len(collection) * width, dtype=dtype)
                collection.foreach_get(field, values)
                digest.update(values.tobytes())
    counters = {field.identifier: len(getattr(bpy.data, field.identifier))
                for field in bpy.data.bl_rna.properties if field.type == "COLLECTION"}
    active = bpy.context.view_layer.objects.active
    return dict(scene=digest.hexdigest(), counters=counters, active=active.name if active else None,
                mode=bpy.context.mode, dirty=bpy.data.is_dirty, undo_available=bpy.ops.ed.undo.poll(),
                file_hash=hashlib.file_digest(source.open("rb"), "sha256").hexdigest())

def batch(name, reference=None):
    queries = [
        dict(id="bounds", type="bounds", targets=[name]),
        dict(id="stats", type="element_stats", target=name),
        dict(id="ray", type="raycast", targets=[name], origin=[0, 0, 100], direction=[0, 0, -1]),
        dict(id="closest", type="closest_point", target=name, point=[0, 0, 100]),
        dict(id="distance", type="distance", a=dict(object=name), b=dict(point=[0, 0, 100])),
    ]
    if reference:
        queries += [dict(id="pair", type="distance", a=dict(object=name), b=dict(object=reference)),
                    dict(id="intersects", type="intersects", a=name, b=reference)]
    return dict(queries=queries)

def measure(args, expected):
    samples, responses = [], []
    for _ in range(5):
        start = time.perf_counter()
        try:
            response = dispatch("measure", args, BridgeContext())
        except BridgeError as error:
            response = {"error": error.code}
        elapsed = time.perf_counter() - start
        samples.append(round(elapsed, 6))
        responses.append(response)
    assert all(result == responses[0] for result in responses)
    codes = [item["error"]["code"] for item in responses[0].get("results", []) if not item["ok"]]
    if "error" in responses[0]:
        codes.append(responses[0]["error"])
    assert codes == expected, responses[0]
    return dict(samples_seconds=samples, median_seconds=statistics.median(samples), max_seconds=max(samples),
                error_codes=codes, deterministic=True)

def grid(name, columns, rows, location=(0, 0, 0)):
    x, y = np.meshgrid(np.arange(columns + 1), np.arange(rows + 1))
    vertices = np.column_stack((x.ravel() / columns, y.ravel() / rows, np.zeros(x.size)))
    indices = np.arange((rows + 1) * (columns + 1)).reshape(rows + 1, columns + 1)
    quads = np.column_stack([array.ravel() for array in
                            (indices[:-1, :-1], indices[:-1, 1:], indices[1:, 1:], indices[1:, :-1])])
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices.tolist(), [], quads.tolist())
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    bpy.context.view_layer.update()
    return obj

mesh = bpy.context.scene.objects["Mesh"]
other = grid("H81a benchmark plane", 1, 1, (100, 100, 100))
before = fingerprint()
reference = measure(batch(mesh.name, other.name), [])
after = fingerprint()
assert before == after and initial_hash == after["file_hash"]
reference["mesh"] = dict(vertices=len(mesh.data.vertices), edges=len(mesh.data.edges), faces=len(mesh.data.polygons))
reference["scene_fingerprint"] = after["scene"]
reference["blend_sha256"] = after["file_hash"]
reference["undo_available_before_and_after"] = after["undo_available"]
reference["datablock_counts_unchanged"] = True
print("REFERENCE", reference, flush=True)

dense = grid("H81a 250k", 500, 500)
scaled = measure(batch(dense.name), [])
print("SCALE", scaled, flush=True)
if len(dense.data.polygons) != 250_000:
    raise AssertionError("Unexpected scale fixture size.")
oversize = grid("H81a 2m", 1000, 2100)
refusal = measure(dict(queries=[dict(id="large", type="bounds", targets=[oversize.name])]), ["BUDGET_EXCEEDED"])
print("REFUSAL", refusal, flush=True)
output.write_text(json.dumps(dict(blender=bpy.app.version_string, reference=reference, faces_250000=scaled,
                                 faces_2100000=refusal), indent=2) + "\n", encoding="utf-8")
