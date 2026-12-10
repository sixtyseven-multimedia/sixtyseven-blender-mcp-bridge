"""Blender H8 selection and new-object transaction tests."""
import json
from pathlib import Path
import sys
from time import perf_counter

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.mesh_transaction import build_mesh_variant
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision, object_revision
from blender_chatgpt_bridge.selection import resolve_selection

assert bpy.app.background and bpy.context.mode == "OBJECT"
source = bpy.data.objects["Cube"]
revision = mesh_revision(source.data)


def select(domain, *criteria, **settings):
    return resolve_selection(source, {"domain": domain, "criteria": list(criteria), **settings})


def criterion(by, **fields):
    return dict(by=by, **fields)


def reject(code, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except BridgeError as error:
        assert error.code == code, (error.code, str(error), error.details)
        return error
    raise AssertionError(f"Expected {code}")


assert select("edges", criterion("direction", axis="+z"))["count"] == 4
assert select("vertices", criterion("extreme", axis="+z", side="max"))["count"] == 4
assert select("faces", criterion("direction", axis="+z"))["count"] == 1
assert select("edges", criterion("rim", of=criterion("direction", axis="+z"), ring="outer"))["count"] == 4
assert select("vertices", criterion("valence", min=3, max=3))["count"] == 8
assert select("edges", criterion("dihedral", min_deg=89, max_deg=91, convexity="convex"))["count"] == 12
assert select("faces", criterion("linked", seed=0, limit_deg=30))["count"] == 1
assert select("faces", criterion("linked", seed=0))["count"] == 6
assert select("vertices", criterion("indices", indices=[0]), grow=1)["count"] == 4
roles = {("s", "end", "vertices"): [2, 4]}
assert resolve_selection(source, {"domain": "vertices", "criteria": [criterion("role", step_id="s", role="end")]},
                         roles=roles)["indices"] == [2, 4]
described = select("edges", criterion("direction", axis="+z"), criterion("everything"))
assert described == select("edges", criterion("direction", axis="+z"), criterion("everything"))
page = resolve_selection(source, {"domain": "edges", "criteria": [criterion("everything")]}, offset=2, limit=3)
assert page["indices"] == [2, 3, 4] and page["truncated"] and page["count"] == 12
reject("REVISION_CONFLICT", select, "faces", criterion("everything"), expected_count={"min": 4, "max": 4})
error = reject("SELECTION_EMPTY", select, "edges", criterion("direction", vector=[1, 1, 1], within_deg=1))
assert error.details["per_criterion"][0]["nearest_miss"] > 45
reject("REVISION_CONFLICT", select, "faces", criterion("indices", indices=[0], mesh_revision="0" * 64))

tag = source.data.attributes.new("mcp_tag_test", "BOOLEAN", "EDGE")
tag.data[1].value = True
assert select("edges", criterion("tag", name="test"))["indices"] == [1]
assert mesh_revision(source.data) == revision
source.data.attributes.remove(tag)
source.scale = (2, 1, 1)
bpy.context.view_layer.update()
world = select("vertices", criterion("box", min=[1.9, -2, -2], max=[2.1, 2, 2]), space="world")
assert world["count"] == 4 and "non_uniform_scale" in world["diagnostics"]["limitations"]
source.scale = (1, 1, 1)
bpy.context.view_layer.update()
source.data.vertices[0].co = source.data.vertices[1].co
findings = dispatch("analyze_geometry", {"name": source.name, "checks": [{"type": "duplicate_vertices"}]},
                    BridgeContext())
finding = findings["findings"][0]
assert dispatch("select_elements", {"name": source.name, "selection": finding["selection_hint"]}, BridgeContext())["indices"] == finding["indices"]
revision = mesh_revision(source.data)
parent = bpy.data.objects.new("H8 parent", None)
bpy.context.scene.collection.objects.link(parent)
source.parent = parent
source.modifiers.new("H8 mirror", "MIRROR")
material = bpy.data.materials.new("H8 material")
source.data.materials.append(material)
bpy.context.view_layer.update()
revision = mesh_revision(source.data)


def state():
    return (len(bpy.data.meshes), len(bpy.data.objects), mesh_revision(source.data),
            object_revision(source), source.hide_viewport, source.hide_render,
            tuple(item.name for item in source.users_collection))


def change(mesh):
    mesh.vertices[0].co.x += 0.125


def noop(*_):
    pass


def fail(*_):
    raise ValueError("Injected failure")


before = state()
reject("REVISION_CONFLICT", build_mesh_variant, bpy, source, "0" * 64, change, noop)
reject("OBJECT_NAME_CONFLICT", build_mesh_variant, bpy, source, revision, change, noop, new_name=source.name)
error = reject("OPERATION_ABORTED", build_mesh_variant, bpy, source, revision, change, noop,
               retire_source=True, after_publish=fail)
assert error.details["failed_step"] == "publish" and error.details["recovery"] == "rolled_back"
assert state() == before
variant, variant_revision, changes = build_mesh_variant(bpy, source, revision, change, noop, retire_source=True)
assert variant.name in changes["created"] and changes["hidden"] == [source.name]
assert variant_revision != revision and mesh_revision(source.data) == revision
assert variant.data is not source.data and variant.parent == source.parent
assert variant.modifiers[0].name == "H8 mirror" and variant.material_slots[-1].material == material
assert set(variant.users_collection) == set(source.users_collection)
assert source.hide_viewport and source.hide_render and not variant.hide_viewport and not variant.hide_render
print("PASS: H8 selection and transaction invariants")

if "--" in sys.argv:
    scene_path, output_path = map(Path, sys.argv[sys.argv.index("--") + 1:])
    bpy.ops.wm.open_mainfile(filepath=str(scene_path), load_ui=False, use_scripts=False)
    obj = bpy.data.objects["Mesh"]
    checks = [
        {"domain": "edges", "criteria": [criterion("direction", axis="+z", within_deg=5)]},
        {"domain": "faces", "criteria": [criterion("extreme", axis="+z", side="max")]}
    ]
    evidence = []
    for selection in checks:
        duration, results = [], []
        for _ in range(3):
            start = perf_counter()
            results.append(resolve_selection(obj, selection))
            duration.append(round(perf_counter() - start, 6))
        assert results[0] == results[1] == results[2]
        evidence.append({"selection": selection, "faces": len(obj.data.polygons),
                         "count": results[0]["count"], "seconds": duration, "digest": results[0]["digest"]})
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
