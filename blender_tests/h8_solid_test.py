"""Analytical solid volumes and invalid-contour isolation in Blender."""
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


def build(name, *, shading="flat", **solid):
    args = {"name": name, "solid": solid, "shading": shading,
            "operation_id": name.replace(" ", "-"), "expected_session_id": session}
    return dispatch("create_solid", validate_operation_args("create_solid", args), context)


def loop(*points):
    return [{"point": list(point)} for point in points]


def volume(name, expected):
    result = dispatch("analyze_geometry", {"name": name}, context)
    assert result["closed_oriented"] and math.isclose(result["signed_volume"], expected, abs_tol=1e-5), result


outer = loop((0, 0), (4, 0), (4, 4), (0, 4))
hole = loop((1, 1), (1, 3), (3, 3), (3, 1))
result = build("Prism", kind="extrude_outline", outline=outer, holes=[hole], height=1)
assert result["changes"]["created"] == ["Prism"]
volume("Prism", 12)

arc_outline = loop((0, 0), (4, 0), (4, 4), (0, 4))
arc_outline[0]["arc_deg"] = 90
build("Arc", kind="extrude_outline", outline=arc_outline, height=1, max_chord_error=0.0005)
arc = dispatch("analyze_geometry", {"name": "Arc"}, context)
assert arc["closed_oriented"] and abs(arc["signed_volume"] - (16 + 4 * (math.pi / 2 - 1))) < 0.008

build("Pattern", kind="extrude_outline", outline=outer, height=1,
      hole_pattern={"origin": [1, 2], "spacing": [2, 1], "rows": 1, "columns": 2, "radius": 0.25, "segments": 32})
volume("Pattern", 16 - 32 * 0.25 ** 2 * math.sin(2 * math.pi / 32))

result = build("Cylinder", kind="revolve", profile=[[1, 0], [1, 2]], segments=64, caps=True)
assert result["closed"]
volume("Cylinder", 64 * math.sin(2 * math.pi / 64))

build("Modulated", kind="revolve", profile=[[1, 0], [1, 2]], segments=64, caps=True,
      radial_modulation={"amplitude": 0.2, "cycles": 4})
radii = [1 + 0.2 * math.cos(8 * math.pi * index / 64) for index in range(64)]
volume("Modulated", math.sin(2 * math.pi / 64) * sum(a * b for a, b in zip(radii, radii[1:] + radii[:1])))

result = build("Hollow", kind="rounded_box", size=[4, 4, 4], radius=0, wall_thickness=1)
assert result["closed"]
volume("Hollow", 56)

result = build("Rounded", kind="rounded_box", size=[4, 3, 2], radius=0.25, segments=4)
assert result["closed"]
rounded = dispatch("analyze_geometry", {"name": "Rounded"}, context)
assert rounded["closed_oriented"] and 21 < rounded["signed_volume"] < 24

shading_failures = []
for solid in (
    {"kind": "extrude_outline", "outline": outer, "height": 1},
    {"kind": "revolve", "profile": [[1, 0], [1, 2]], "segments": 16, "caps": True},
    {"kind": "rounded_box", "size": [4, 3, 2], "radius": 0.25, "segments": 4},
):
    for shading in ("flat", "smooth"):
        name = f"{solid['kind']}-{shading}"
        result = build(name, shading=shading, **solid)
        polygons = bpy.data.objects[result["name"]].data.polygons
        smooth_count = sum(face.use_smooth for face in polygons)
        print(f"SHADING create_solid {name}: {smooth_count}/{len(polygons)} smooth", flush=True)
        if not polygons or smooth_count != (len(polygons) if shading == "smooth" else 0):
            shading_failures.append(name)
assert not shading_failures, f"Unexpected face shading: {shading_failures}"

before = len(bpy.data.objects), len(bpy.data.meshes)
try:
    build("Invalid", kind="extrude_outline", outline=outer,
          holes=[loop((-1, -1), (-1, 1), (1, 1), (1, -1))], height=2)
except BridgeError as error:
    assert error.code == "GEOMETRY_REJECTED", error.code
else:
    raise AssertionError("Expected the invalid hole to be refused.")
assert before == (len(bpy.data.objects), len(bpy.data.meshes))
print("PASS: perforated prism, cylinder, hollow and rounded boxes, invalid topology isolation")

if "--" in sys.argv:
    start = perf_counter()
    build("Dense shell", kind="rounded_box", size=[4, 4, 4], radius=0.3, segments=32, wall_thickness=0.1)
    elapsed = perf_counter() - start
    data = bpy.data.objects["Dense shell"].data
    assert len(data.polygons) > 40000 and elapsed < 9
    start = perf_counter()
    try:
        build("Oversized revolution", kind="revolve", profile=[[1, i / 10] for i in range(256)],
              segments=256, caps=True)
    except BridgeError as error:
        assert error.code == "BUDGET_EXCEEDED"
    else:
        raise AssertionError("Oversized revolution should exceed its output budget.")
    rejected = perf_counter() - start
    assert bpy.data.objects.get("Oversized revolution") is None
    output = Path(sys.argv[sys.argv.index("--") + 1])
    output.write_text(json.dumps({"dense_shell": {"faces": len(data.polygons), "seconds": elapsed},
                                  "oversized_revolution": {"error": "BUDGET_EXCEEDED", "seconds": rejected}},
                                 indent=2) + "\n", encoding="utf-8")
