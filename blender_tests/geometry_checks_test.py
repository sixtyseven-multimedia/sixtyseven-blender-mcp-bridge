"""Analytical gates for the seven optional Analyze Geometry checks."""
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.operations import geometry_checks

assert bpy.app.background and not bpy.data.filepath
cube_vertices = [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
                 (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]
cube_faces = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
quad = [(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)]


def fixture(name, vertices, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return name


def analyze(name, **args):
    return dispatch("analyze_geometry", dict(name=name, **args), BridgeContext())


def check(name, kind, expected, **options):
    before = analyze(name)
    mesh_count = len(bpy.data.meshes)
    args = dict(checks=[dict(type=kind, **options)])
    result = analyze(name, **args)
    assert result == analyze(name, **args), kind
    assert analyze(name) == before and len(bpy.data.meshes) == mesh_count, kind
    finding, = result["findings"]
    assert finding["code"] == kind and finding["count"] == expected, finding
    assert result["revision"] == before["revision"]
    if expected:
        assert finding["selection_hint"]["criteria"] == [
            dict(by="indices", indices=finding["indices"], mesh_revision=result["mesh_revision"])]
    return result, finding


cube = fixture("Outward", cube_vertices, cube_faces)
duplicates = fixture("Duplicates", quad + [quad[0]], [(0,1,2,3)])
plane = fixture("Plane", quad, [(0,1,2,3)])
warped = fixture("Warped", quad[:3] + [(-1,1,1)], [(0,1,2,3)])
inward = fixture("Inward", cube_vertices, [tuple(reversed(f)) for f in cube_faces])
crossing = fixture("Crossing", [(-2,-2,0),(2,-2,0),(0,2,0),(0,-1,-1),(0,1,-1),(0,0,1)],
                   [(0,1,2),(3,4,5)])
touching = fixture("Touching", quad, [(0,1,2),(0,2,3)])
offset = fixture("Offset", [(x+1,y,z) for x,y,z in cube_vertices], cube_faces)
thin = fixture("Thin", [(x,y,z*.05) for x,y,z in cube_vertices], cube_faces)
assert check(duplicates, "duplicate_vertices", 2)[1]["pair_count"] == 1
check(plane, "duplicate_vertices", 0)
assert check(warped, "planarity", 1, tolerance=.01)[1]["max_deviation"] > .01
check(plane, "planarity", 0, tolerance_rel=.001)
check(cube, "poles", 8)
grid = fixture("Quad grid", [(x,y,0) for y in range(3) for x in range(3)],
               [(0,1,4,3),(1,2,5,4),(3,4,7,6),(4,5,8,7)])
assert 4 not in check(grid, "poles", 8)[1]["indices"]
triangle = fixture("Triangle", quad[:3], [(0,1,2)])
check(triangle, "poles", 0)
assert math.isclose(check(inward, "normal_orientation", 6)[1]["signed_volume"], -8)
assert check(cube, "normal_orientation", 0)[1]["orientation"] == "outward"
assert check(plane, "normal_orientation", 0)[1]["orientation"] == "unknown"
cross, crossing_finding = check(crossing, "self_intersections", 2)
assert cross["self_intersections_checked"] and crossing_finding["pair_count"] == 1
check(cube, "self_intersections", 0)
check(touching, "self_intersections", 0)
check(cube, "mirror_symmetry", 0, axis="x")
assert check(offset, "mirror_symmetry", 4, axis="x")[1]["max_deviation"] > 1
check(offset, "mirror_symmetry", 0, plane={"point":[1,0,0],"normal":[2,0,0]})
assert check(thin, "thickness", 2, min_thickness=.2, samples=6)[1]["class"] == "heuristic"
check(cube, "thickness", 0, min_thickness=.2)
for evaluated in (False, True):
    assert json.dumps(analyze(cube, evaluated=evaluated)) == json.dumps(analyze(cube, evaluated=evaluated, checks=[]))
assert analyze(cube, evaluated=True, checks=[{"type":"normal_orientation"}])["findings"][0]["count"] == 0
for invalid in ([{"type":"thickness"}], [{"type":"mirror_symmetry","axis":"x","plane":{"point":[0,0,0],"normal":[0,0,0]}}],
                [{"type":"planarity","tolerance":.1,"tolerance_rel":.1}], [{"type":"poles","samples":2}]):
    try:
        analyze(cube, checks=invalid)
    except BridgeError as error:
        assert error.code == "VALIDATION_ERROR", error
    else:
        raise AssertionError(invalid)
crowded = fixture("Crowded", [quad[0]] * 129, [])
_, truncated = check(crowded, "duplicate_vertices", 129)
assert truncated["truncated"] and len(truncated["indices"]) == 128
with patch.object(geometry_checks, "BVH_FACE_LIMIT", 1):
    try:
        analyze(cube, evaluated=True, checks=[{"type":"self_intersections"}])
    except BridgeError as error:
        assert error.code == "BUDGET_EXCEEDED"
    else:
        raise AssertionError("Missing source face preflight")
with patch.object(geometry_checks, "CHECK_SECONDS", 0):
    try:
        analyze(cube, checks=[{"type":"poles"}])
    except BridgeError as error:
        assert error.code == "BUDGET_EXCEEDED"
    else:
        raise AssertionError("Missing cooperative check deadline")
print("PASS: seven check gates, crossing/touching, validation, determinism and byte-identical empty checks")
