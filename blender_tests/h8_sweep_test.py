"""Analytical straight sweep and curve/round/helix probes."""
import json
import math
from pathlib import Path
import sys
from uuid import uuid4
from time import perf_counter

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.validation import validate_operation_args

assert bpy.app.background and not bpy.data.filepath
context = BridgeContext()
session = str(uuid4())


def run(name, path, profile, **fields):
    args = {"name": name, "operation_id": name, "expected_session_id": session,
            "path": path, "profile": profile, **fields}
    return dispatch("create_sweep", validate_operation_args("create_sweep", args), context)


def measure(name):
    result = dispatch("analyze_geometry", {"name": name}, context)
    assert result["closed_oriented"], result
    return result["signed_volume"]


path = {"kind": "points", "points": [[0, 0, 0], [0, 0, 5]]}
profile = {"kind": "polygon", "outline": [{"point": p} for p in [[-2,-2], [2,-2], [2,2], [-2,2]]],
           "holes": [[{"point": p} for p in [[-1,-1], [1,-1], [1,1], [-1,1]]]]}
assert run("Perforated", path, profile)["changes"]["created"] == ["Perforated"]
assert math.isclose(measure("Perforated"), 60, abs_tol=1e-5)
circle = {"kind": "circle", "radius": 0.1}
run("Rounded", {"kind": "points", "points": [[0,0,0], [2,0,0], [2,3,0]]}, circle,
    join="round", round_radius=0.25)
assert 0.13 < measure("Rounded") < 0.17
run("Helix", {"kind": "helix", "radius": 1, "pitch": 2, "turns": 1}, circle)
assert 0.18 < measure("Helix") < 0.23
run("Closed", {"kind": "helix", "radius": 1, "pitch": 0, "turns": 1}, circle, closed=True)
assert 0.17 < measure("Closed") < 0.22

curve = dispatch("create_curve", {"name": "Curve", "kind": "poly",
                                  "points": [{"co": [0, 0, 0]}, {"co": [0, 0, 2]}]}, context)
run("FromCurve", {"kind": "curve_object", "name": curve["name"]},
    {"kind": "rounded_rect", "size": [2, 1], "radius": 0})
assert math.isclose(measure("FromCurve"), 4, abs_tol=1e-5)
profile_curve = dispatch("create_curve", {"name": "Profile", "kind": "poly", "cyclic": True,
    "points": [{"co": point} for point in [[-1,-1,0], [1,-1,0], [1,1,0], [-1,1,0]]]}, context)
run("FromProfile", path, {"kind": "curve_object", "name": profile_curve["name"]},
    stations=[{"at": 0, "scale": 1}, {"at": 1, "scale": 2}])
assert math.isclose(measure("FromProfile"), (4 + 8 + 16) * 5 / 3, abs_tol=1e-5)
shading_failures = []
for shading in ("flat", "smooth"):
    result = run(f"Sweep-{shading}", path, circle, shading=shading)
    polygons = bpy.data.objects[result["name"]].data.polygons
    smooth_count = sum(face.use_smooth for face in polygons)
    print(f"SHADING create_sweep {shading}: {smooth_count}/{len(polygons)} smooth", flush=True)
    if not polygons or smooth_count != (len(polygons) if shading == "smooth" else 0):
        shading_failures.append(shading)
assert not shading_failures, f"Unexpected face shading: {shading_failures}"

before = len(bpy.data.objects), len(bpy.data.meshes)
try:
    run("Rejected", {"kind": "points", "points": [[0,0,0], [2,0,0], [2,3,0]]}, circle, miter_limit=1)
except BridgeError as error:
    assert error.code == "GEOMETRY_REJECTED", error.code
else:
    raise AssertionError("Expected a limited-miter rejection.")
assert before == (len(bpy.data.objects), len(bpy.data.meshes))
print("PASS: perforated straight sweep, round joins, helix, closed path, curve path and bounded miter")

if "--" in sys.argv:
    record = {}
    for count in (900, 950):
        long_path = {"kind": "points", "points": [[0, 0, i] for i in range(count)]}
        start = perf_counter()
        try:
            result = run("Dense"+str(count), long_path, {"kind": "circle", "radius": 1})
        except BridgeError as error:
            assert count == 950 and error.code == "BUDGET_EXCEEDED"
            row = {"error": error.code}
        else:
            assert count == 900
            row = {"vertices": len(bpy.data.objects[result["name"]].data.vertices)}
        row["seconds"] = perf_counter() - start
        record[str(count)] = row
    output = Path(sys.argv[sys.argv.index("--") + 1])
    output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
