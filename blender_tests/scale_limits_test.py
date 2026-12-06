"""Scale and limit regression for the raised geometry bounds. Run ONLY in a separate factory-startup Blender.

    blender -b --factory-startup --python blender_tests/scale_limits_test.py -- [vertex_counts] [out.json]

Builds closed sphere meshes of the requested sizes with the Blender data API (an imported-asset stand-in),
then drives the real dispatcher. Default sizes keep the run short; pass e.g. 16000,100000,1000000 for the
full ladder. Timings are written as JSON and are measurements, not pass/fail thresholds; the assertions are
correctness, rejection and no-leak checks.
"""
from pathlib import Path
import json
import math
import sys
import time

import bpy
import bmesh
assert bpy.app.background and not bpy.data.filepath
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError
import blender_chatgpt_bridge.operations.preview_views as preview_views
import blender_chatgpt_bridge.operations.mesh as mesh_ops
import blender_chatgpt_bridge.operations.forms as form_ops

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SIZES = [int(x) for x in (argv[0] if argv else "16000,100000").split(",")]
OUT = argv[1] if len(argv) > 1 else None
CTX = BridgeContext(project_root=str(ROOT), temp_dir=str(ROOT / "dist" / "preview-tests"))
results = {}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def call(op, **args):
    return dispatch(op, args, CTX)


def timed(table, label, fn):
    start = time.perf_counter()
    value = fn()
    table[label] = round(time.perf_counter() - start, 3)
    print(f"  {label}: {table[label]} s", flush=True)
    return value


def sphere(name, vertices, location=(0.0, 0.0, 0.0), radius=1.0):
    """Closed UV sphere with about `vertices` vertices (numpy-built, linked into the scene)."""
    import numpy as np
    rings = max(4, int(math.sqrt(vertices / 2)))      # latitude bands
    seg = max(6, (vertices - 2) // (rings - 1))      # longitude segments
    lat = np.linspace(0, math.pi, rings + 1)[1:-1]
    lon = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    ring = np.stack([np.outer(np.sin(lat), np.cos(lon)), np.outer(np.sin(lat), np.sin(lon)),
                     np.repeat(np.cos(lat)[:, None], seg, axis=1)], axis=-1).reshape(-1, 3) * radius
    co = np.vstack([ring, [[0, 0, radius]], [[0, 0, -radius]]]).astype(np.float32)
    top, bottom = len(ring), len(ring) + 1
    idx = np.arange(len(ring)).reshape(rings - 1, seg)
    nxt = np.roll(idx, -1, axis=1)
    quads = np.stack([idx[:-1], idx[1:], nxt[1:], nxt[:-1]], axis=-1).reshape(-1, 4)
    tris_top = np.stack([np.full(seg, top), idx[0], nxt[0]], axis=-1)
    tris_bottom = np.stack([np.full(seg, bottom), nxt[-1], idx[-1]], axis=-1)
    loops = np.concatenate([quads.ravel(), tris_top.ravel(), tris_bottom.ravel()]).astype(np.int32)
    totals = np.concatenate([np.full(len(quads), 4), np.full(2 * seg, 3)]).astype(np.int32)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(co)); mesh.vertices.foreach_set("co", co.ravel())
    mesh.loops.add(len(loops)); mesh.loops.foreach_set("vertex_index", loops)
    mesh.polygons.add(len(totals)); mesh.polygons.foreach_set("loop_total", totals)
    mesh.polygons.foreach_set("loop_start", (np.cumsum(totals) - totals).astype(np.int32))
    mesh.update(calc_edges=True)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    return obj


def expect_error(op, code, **args):
    objects, meshes = set(bpy.data.objects.keys()), set(bpy.data.meshes.keys())
    try:
        call(op, **args)
    except BridgeError as exc:
        check(exc.code == code, f"{op}: expected {code}, got {exc.code}: {exc.message}")
    else:
        raise AssertionError(f"{op}: unexpected success")
    check(set(bpy.data.objects.keys()) == objects and set(bpy.data.meshes.keys()) == meshes, f"{op}: failure leaked data")


for size in SIZES:
    print(f"== about {size} vertices", flush=True)
    table = results[str(size)] = {}
    name = f"Scale_{size}"
    obj = timed(table, "build_mesh", lambda: sphere(name, size))
    table.update(vertices=len(obj.data.vertices), edges=len(obj.data.edges), faces=len(obj.data.polygons), corners=len(obj.data.loops))
    bpy.context.view_layer.update()

    page = timed(table, "get_mesh_page", lambda: call("get_mesh", name=name, domain="faces", offset=len(obj.data.polygons) // 2, limit=4096))
    check(len(page["elements"]) == min(4096, len(obj.data.polygons) - len(obj.data.polygons) // 2), "page size")
    check(page["revision_kind"] == "base_mesh_local_v2" and len(page["revision"]) == 64, "revision shape")
    again = call("get_mesh", name=name, domain="vertices", limit=2)
    check(again["revision"] == page["revision"], "revision is deterministic")
    check(page["counts"]["vertices"] == table["vertices"], "counts")
    revision = page["revision"]

    analysis = timed(table, "analyze_geometry", lambda: call("analyze_geometry", name=name))
    check(analysis["closed_oriented"], "sphere is closed and oriented")

    image = timed(table, "preview_solid_512", lambda: call("render_preview", width=512, height=512, samples=1, format="jpeg", view_mode="solid", view="iso", focus_names=[name]))
    check(image["byte_size"] > 1000 and image["width"] == 512, "preview image")
    timed(table, "preview_scene_512", lambda: call("render_preview", width=512, height=512, samples=1, format="jpeg", view_mode="scene", view="camera")) if False else None

    r = timed(table, "edit_translate_all", lambda: call("edit_mesh", name=name, new_name=name + "_t", expected_revision=revision, operation="translate", selection={"mode": "all"}, delta=[0.0, 0.0, 0.1]))
    check(r["counts"]["vertices"] == table["vertices"], "translate keeps topology")
    r = timed(table, "set_shading", lambda: call("set_shading", name=name, new_name=name + "_s", expected_revision=revision, mode="smooth"))
    r = timed(table, "edit_recalculate_normals", lambda: call("edit_mesh", name=name, new_name=name + "_n", expected_revision=revision, operation="recalculate_normals"))
    r = timed(table, "edit_bevel_2000_edges", lambda: call("edit_mesh", name=name, new_name=name + "_b", expected_revision=revision, operation="bevel", selection={"mode": "indices", "indices": list(range(len(obj.data.edges) // 3, len(obj.data.edges) // 3 + 4000, 2))}, offset=0.0005, segments=2))
    check(r["counts"]["vertices"] > table["vertices"], "bevel adds vertices")
    if table["faces"] <= mesh_ops.TOPOLOGY_LIMITS["inset"]:
        r = timed(table, "edit_inset_1000_faces", lambda: call("edit_mesh", name=name, new_name=name + "_i", expected_revision=revision, operation="inset", selection={"mode": "indices", "indices": list(range(200, 3200, 3))}, thickness=0.0001))
    r = timed(table, "edit_extrude_1000_faces", lambda: call("edit_mesh", name=name, new_name=name + "_x", expected_revision=revision, operation="extrude", selection={"mode": "indices", "indices": list(range(200, 3200, 3))}, delta=[0.003, 0.002, 0.01]))
    if table["faces"] <= mesh_ops.TOPOLOGY_LIMITS["subdivide"]:
        r = timed(table, "edit_subdivide_all", lambda: call("edit_mesh", name=name, new_name=name + "_d", expected_revision=revision, operation="subdivide", selection={"mode": "all"}, cuts=1))
    r = timed(table, "edit_bisect", lambda: call("edit_mesh", name=name, new_name=name + "_c", expected_revision=revision, operation="bisect", plane_point=[0, 0, 0.2], plane_normal=[0, 0, 1]))
    check(get_rev := call("get_mesh", name=name, limit=1)["revision"], "source readable")
    check(get_rev == revision, "source mesh was not mutated by any edit")

    # Evaluated reads: a Solidify stack scales; limit-surface subdivision above its budget is refused up front.
    call("add_modifier", object_name=name, modifier_type="solidify", thickness=0.01)
    ev = timed(table, "evaluate_solidify_page", lambda: call("evaluate_mesh", name=name, domain="faces", offset=0, limit=4096))
    check(ev["counts"]["faces"] > table["faces"], "evaluated mesh is larger")
    obj.modifiers.clear()
    call("add_modifier", object_name=name, modifier_type="subdivision_surface", levels_viewport=1, levels_render=1)
    if len(obj.data.loops) > 32_768:
        expect_error("evaluate_mesh", "BUDGET_EXCEEDED", name=name, domain="faces", limit=4)
    else:
        timed(table, "evaluate_subsurf_page", lambda: call("evaluate_mesh", name=name, domain="faces", offset=0, limit=4096))
    obj.modifiers.clear()

    # clean up everything created for this size
    for o in [o for o in bpy.data.objects if o.name.startswith(name)]:
        bpy.data.objects.remove(o, do_unlink=True)
    for m in [m for m in bpy.data.meshes if m.users == 0]:
        bpy.data.meshes.remove(m)

# Revision tokens: base mesh tokens moved from base_mesh_local_v1 to v2 (raw-array digest). A token from before the
# change, or any foreign token, must be refused as stale (409) without side effects; there is no migration.
print("== revision tokens", flush=True)
rev_obj = sphere("RevToken", 3000)
bpy.context.view_layer.update()
first = call("get_mesh", name="RevToken", limit=1)
check(first["revision_kind"] == "base_mesh_local_v2", "get_mesh reports base_mesh_local_v2")
check(len(first["revision"]) == 64 and set(first["revision"]) <= set("0123456789abcdef"), "revision is a SHA-256 hex digest")
check(call("get_mesh", name="RevToken", limit=1)["revision"] == first["revision"], "token is stable for unchanged data")
legacy = __import__("hashlib").sha256(json.dumps([[list(v.co) for v in rev_obj.data.vertices[:8]]]).encode()).hexdigest()
for stale in (legacy, "0" * 64):
    objects = set(bpy.data.objects.keys())
    try:
        call("edit_mesh", name="RevToken", new_name="RevTokenEdit", expected_revision=stale, operation="translate", selection={"mode": "all"}, delta=[0.0, 0.0, 1.0])
    except BridgeError as exc:
        check(exc.status == 409 and "Stale" in exc.message, f"old token refused as stale: {exc.status} {exc.message}")
    else:
        raise AssertionError("old token was accepted")
    check(set(bpy.data.objects.keys()) == objects, "refused old token created nothing")
ok = call("edit_mesh", name="RevToken", new_name="RevTokenEdit", expected_revision=first["revision"], operation="translate", selection={"mode": "all"}, delta=[0.0, 0.0, 1.0])
check(ok["revision_kind"] == "base_mesh_local_v2" and ok["revision"] != first["revision"], "current token accepted; result carries a new v2 token")
rev_obj.data.vertices[0].co.x += 0.5
rev_obj.data.update()
check(call("get_mesh", name="RevToken", limit=1)["revision"] != first["revision"], "token changes with the data")
for n in ("RevToken", "RevTokenEdit"):
    bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
for m in [m for m in bpy.data.meshes if m.users == 0]:
    bpy.data.meshes.remove(m)

# Boolean: exact solver at its new per-operand budget (measured), plus the rejection above it.
print("== boolean", flush=True)
table = results["boolean"] = {}
a = sphere("BoolA", 39_000, (0, 0, 0))
b = sphere("BoolB", 39_000, (0.8, 0.1, 0.05))
bpy.context.view_layer.update()
ra = call("analyze_geometry", name="BoolA")
rb = call("analyze_geometry", name="BoolB")
table.update(faces_each=len(a.data.polygons))
check(len(a.data.polygons) <= form_ops.BOOLEAN_FACES and len(a.data.vertices) <= form_ops.BOOLEAN_VERTICES, "boolean operands inside the budget")
r = timed(table, "boolean_difference", lambda: call("boolean", name="BoolA", operand_name="BoolB", new_name="BoolR", expected_revision=ra["revision"], operand_revision=rb["revision"], operation="difference"))
check(call("analyze_geometry", name="BoolR")["closed_oriented"], "boolean result closed")
big = sphere("BoolBig", form_ops.BOOLEAN_VERTICES + 4000, (0, 0, 3))
rbig = call("analyze_geometry", name="BoolBig")
expect_error("boolean", "VALIDATION_ERROR", name="BoolBig", operand_name="BoolB", new_name="BoolX", expected_revision=rbig["revision"], operand_revision=rb["revision"], operation="union")

# Rejection paths, exercised by lowering the budgets instead of allocating multi-million-element meshes.
print("== rejections", flush=True)
small = sphere("RejectMe", 2_000)
rev = call("get_mesh", name="RejectMe", limit=1)["revision"]
saved = dict(preview_views.__dict__), dict(mesh_ops.TOPOLOGY_LIMITS)
try:
    preview_views.MESH_BUDGET_SOLID = (100, 100, 100)
    expect_error("render_preview", "VALIDATION_ERROR", width=64, height=64, samples=1, format="jpeg", view_mode="solid", view="iso", focus_names=["RejectMe"])
    preview_views.MESH_BUDGET_SOLID = saved[0]["MESH_BUDGET_SOLID"]
    mesh_ops.TOPOLOGY_LIMITS["bevel"] = 100
    expect_error("edit_mesh", "VALIDATION_ERROR", name="RejectMe", new_name="RejectB", expected_revision=rev, operation="bevel", selection={"mode": "all"}, offset=0.01, segments=1)
    mesh_ops.TOPOLOGY_LIMITS["subdivide"] = 10_000_000
    mesh_ops.MAX_FACES = 1000
    expect_error("edit_mesh", "VALIDATION_ERROR", name="RejectMe", new_name="RejectD", expected_revision=rev, operation="subdivide", selection={"mode": "all"}, cuts=4)
finally:
    preview_views.__dict__.update(saved[0]); mesh_ops.TOPOLOGY_LIMITS.update(saved[1]); mesh_ops.MAX_FACES = 2_097_152
check(call("get_mesh", name="RejectMe", limit=1)["revision"] == rev, "rejections leave the source untouched")

if OUT:
    Path(OUT).write_text(json.dumps(results, indent=1), encoding="utf-8")
print("SCALE LIMITS TEST OK", json.dumps({k: v for k, v in results.items()}), flush=True)
