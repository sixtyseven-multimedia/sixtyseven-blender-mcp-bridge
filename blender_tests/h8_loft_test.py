"""Verify optional loft extensions in an isolated Blender process."""
import math
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.validation import validate_operation_args

assert bpy.app.background and not bpy.data.filepath


def square(z):
    return [[0, 0, z], [2, 0, z], [2, 2, z], [0, 2, z]]


context = BridgeContext()
result = dispatch("loft_profiles", {"name": "Legacy", "profiles": [square(0), square(1)], "closed": True}, context)
legacy = bpy.data.objects[result["name"]].data
assert len(legacy.vertices) == 8 and len(legacy.polygons) == 4
assert [tuple(face.vertices) for face in legacy.polygons] == [
    (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)
]

top = list(reversed(square(1)))
bottom = list(reversed(square(0)))
top = top[1:] + top[:1]
result = dispatch("loft_profiles", {"name": "Capped", "profiles": [bottom, top], "closed": True,
                                   "caps": True, "alignment": "nearest"}, context)
mesh = bpy.data.objects[result["name"]].data
assert len(mesh.vertices) == 8 and len(mesh.polygons) == 6
checks = dispatch("analyze_geometry", {"name": "Capped"}, context)
assert checks["closed_oriented"] and math.isclose(checks["signed_volume"], 4, abs_tol=1e-6), checks

a, b = square(0), square(1)
b.insert(1, [1, 0, 1])
result = dispatch("loft_profiles", {"name": "Smooth", "profiles": [a, b], "closed": True,
                                   "caps": True, "resample": 4, "interpolation": "smooth"}, context)
mesh = bpy.data.objects[result["name"]].data
assert len(mesh.vertices) == 20 and len(mesh.polygons) == 18
checks = dispatch("analyze_geometry", {"name": "Smooth"}, context)
assert checks["closed_oriented"] and math.isclose(checks["signed_volume"], 4, abs_tol=1e-6), checks

before = (len(bpy.data.meshes), len(bpy.data.objects))
try:
    dispatch("loft_profiles", {"name": "Rejected", "closed": True, "caps": True,
                               "profiles": [square(0), [[0, 0, 1], [2, 2, 1], [0, 2, 1], [2, 0, 1]]]}, context)
except BridgeError as error:
    assert error.code == "GEOMETRY_REJECTED", error.code
else:
    raise AssertionError("Expected self-intersecting cap rejection.")
assert before == (len(bpy.data.meshes), len(bpy.data.objects))
print("PASS: original ruled loft, aligned caps, resampling, smooth interpolation and no-write rejection")
