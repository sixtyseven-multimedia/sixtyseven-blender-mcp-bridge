"""Analytic measure vectors adapted from the project's H81a test prototype."""

import hashlib
import json
import math
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from blender_chatgpt_bridge.operations import measure as M

assert bpy.app.background and not bpy.data.filepath
options = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
STAGE = int(options[0]) if options else 5
OUT = Path(options[1]) if len(options) > 1 else None
QUERY_STAGE = dict(bounds=3, element_stats=3, raycast=4, closest_point=4, distance=5, intersects=5)

CUBE_V = lambda h=1.0: [(-h,-h,-h),(h,-h,-h),(h,h,-h),(-h,h,-h),(-h,-h,h),(h,-h,h),(h,h,h),(-h,h,h)]
CUBE_F = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]

def upd(): bpy.context.view_layer.update()
def reset():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes): bpy.data.meshes.remove(m)
def mk(name, verts, faces, loc=(0,0,0), scale=(1,1,1), rot=(0,0,0)):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    ob.location, ob.scale, ob.rotation_euler = loc, scale, rot; return ob
def cube(name, half=1.0, **kw): return mk(name, CUBE_V(half), CUBE_F, **kw)
def box(name, sx, sy, sz, **kw):
    x, y, z = sx/2, sy/2, sz/2
    return mk(name, [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)], CUBE_F, **kw)
def sphere(name, seg, rings, r, loc=(0,0,0)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); ob.location = loc; return ob
def fingerprint():
    h = hashlib.sha256()
    for o in sorted(bpy.data.objects, key=lambda o: o.name):
        h.update(repr((o.name, o.type, [tuple(r) for r in o.matrix_world], o.hide_viewport, o.hide_get() if o.name in bpy.context.view_layer.objects else None, o.select_get() if o.name in bpy.context.view_layer.objects else None,
                       [(m.name, m.type, m.show_viewport) for m in o.modifiers], o.parent.name if o.parent else None)).encode())
        if o.type == "MESH":
            me = o.data; h.update(np.array([v.co[:] for v in me.vertices]).tobytes()); h.update(repr([tuple(p.vertices) for p in me.polygons]).encode())
    h.update(repr((len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.materials), len(bpy.data.collections))).encode())
    return h.hexdigest()

FAILS, RESULTS = [], []
def run(req): return M.measure(req)
def res_of(out, i): return out["results"][i]
def ok(cond, msg, ctx=None):
    if not cond: FAILS.append(dict(msg=msg, ctx=ctx))
    return bool(cond)
def near(a, b, tol): return a is not None and abs(a - b) <= tol
def vnear(a, b, tol): return a is not None and all(abs(x - y) <= tol for x, y in zip(a, b))

def case(vid, title, build, queries, check, tol_note=""):
    if any(QUERY_STAGE[query["type"]] > STAGE for query in queries):
        return
    reset(); build(); upd()
    fp0 = fingerprint(); req = dict(queries=queries)
    t0 = time.perf_counter(); o1 = run(req); dt = time.perf_counter() - t0
    o2 = run(req); fp1 = fingerprint()
    before = len(FAILS)
    ok(json.dumps(o1, sort_keys=True) == json.dumps(o2, sort_keys=True), f"{vid}: not deterministic")
    ok(fp0 == fp1, f"{vid}: scene changed by read-only measure")
    try: check(o1)
    except Exception as e: ok(False, f"{vid}: checker exception {e!r}", o1)
    RESULTS.append(dict(id=vid, title=title, passed=len(FAILS) == before, seconds=round(dt, 4), tol=tol_note, result=o1["results"]))

TOL = 1e-5   # reference tolerance (blender units) for analytic cube cases

# ---------------- BOUNDS
def b1():
    case("B1", "cube 2 at (1,2,3)", lambda: cube("c", loc=(1,2,3)), [dict(id="q", type="bounds", targets=["c"])],
         lambda o: (ok(vnear(res_of(o,0)["result"]["objects"][0]["min"], (0,1,2), TOL), "B1 min"), ok(vnear(res_of(o,0)["result"]["objects"][0]["size"], (2,2,2), TOL), "B1 size")))
b1()
def b2():
    def check(o):
        w, ob = res_of(o,0)["result"], res_of(o,1)["result"]
        ok(vnear(w["objects"][0]["size"], (4,2,6), TOL), "B2 world size", w); ok(vnear(ob["objects"][0]["size"], (2,4,6), TOL), "B2 object-axes size", ob)
    case("B2", "box 2x4x6 rotated 90deg z: world vs object axes", lambda: box("b", 2,4,6, rot=(0,0,math.radians(90))),
         [dict(id="w", type="bounds", targets=["b"]), dict(id="o", type="bounds", targets=["b"], frame="object_axes")], check)
b2()
case("B3", "non-uniform scale (1,3,.5) and negative scale", lambda: (cube("n", scale=(1,3,.5)), cube("m", scale=(-1,1,1), loc=(10,0,0))),
     [dict(id="n", type="bounds", targets=["n"]), dict(id="m", type="bounds", targets=["m"])],
     lambda o: (ok(vnear(res_of(o,0)["result"]["objects"][0]["size"], (2,6,1), TOL), "B3 nonuniform"), ok(vnear(res_of(o,1)["result"]["objects"][0]["size"], (2,2,2), TOL), "B3 neg"), ok(vnear(res_of(o,1)["result"]["objects"][0]["center"], (10,0,0), TOL), "B3 neg centre")))
def b4_build():
    c = cube("s"); m = c.modifiers.new("S", "SUBSURF"); m.levels = 3
def b4_check(o):
    ev, ba = res_of(o,0)["result"]["objects"][0], res_of(o,1)["result"]["objects"][0]
    ok(near(ev["max"][0], 0.839506, 2e-5), "B4 evaluated max (observation Blender 5.3)", ev); ok(vnear(ba["max"], (1,1,1), TOL), "B4 base max", ba)
case("B4", "subsurf: evaluated bounds shrink (obj.bound_box would lie)", b4_build, [dict(id="e", type="bounds", targets=["s"]), dict(id="b", type="bounds", targets=["s"], geometry="base")], b4_check, "evaluated value is an observation, not analytic")
def b5_build():
    c = cube("a", .5); m = c.modifiers.new("A", "ARRAY"); m.fit_type = "FIT_LENGTH"; m.fit_length = 4; m.relative_offset_displace = (1.5,0,0)
case("B5", "Length-driven Array refused by the shared evaluation allowlist; base still measurable", b5_build,
     [dict(id="e", type="bounds", targets=["a"]), dict(id="b", type="bounds", targets=["a"], geometry="base")],
     lambda o: (ok(res_of(o,0).get("error", {}).get("code") == "GEOMETRY_REJECTED", "B5 allowlist"),
                ok(vnear(res_of(o,1)["result"]["objects"][0]["max"], (.5,.5,.5), TOL), "B5 base")))
case("B6", "union of two objects", lambda: (cube("u1"), cube("u2", loc=(5,0,0))), [dict(id="u", type="bounds", targets=["u1","u2"])],
     lambda o: (ok(vnear(res_of(o,0)["result"]["union"]["min"], (-1,-1,-1), TOL), "B6 min"), ok(vnear(res_of(o,0)["result"]["union"]["max"], (6,1,1), TOL), "B6 max")))
case("B7", "unit cube rotated 45deg: world size sqrt2", lambda: box("r", 1,1,1, rot=(0,0,math.radians(45))), [dict(id="r", type="bounds", targets=["r"])],
     lambda o: ok(vnear(res_of(o,0)["result"]["objects"][0]["size"], (math.sqrt(2), math.sqrt(2), 1), TOL), "B7"))
def b8_build():
    par = bpy.data.objects.new("par", None); bpy.context.scene.collection.objects.link(par); par.scale = (1,3,1)
    ch = cube("ch"); ch.parent = par; ch.rotation_euler = (0,0,math.radians(30))
case("B8", "sheared child: object_axes refused, world allowed", b8_build, [dict(id="o", type="bounds", targets=["ch"], frame="object_axes"), dict(id="w", type="bounds", targets=["ch"])],
     lambda o: (ok(res_of(o,0)["ok"] is False and res_of(o,0)["error"]["code"] == "GEOMETRY_REJECTED", "B8 object_axes must be rejected", res_of(o,0)), ok(res_of(o,1)["ok"], "B8 world ok")))
def b9_build():
    c = cube("h"); c.modifiers.new("S", "SUBSURF"); c.hide_viewport = True
case("B9", "hide_viewport object: evaluated refused (silent base mesh otherwise), base allowed", b9_build, [dict(id="e", type="bounds", targets=["h"]), dict(id="b", type="bounds", targets=["h"], geometry="base")],
     lambda o: (ok(res_of(o,0)["ok"] is False and res_of(o,0)["error"]["code"] == "EVALUATION_UNAVAILABLE", "B9 evaluated", res_of(o,0)), ok(res_of(o,1)["ok"], "B9 base")))
case("B10", "partial success: unknown object and non-mesh", lambda: (cube("k"), bpy.context.scene.collection.objects.link(bpy.data.objects.new("emp", None))),
     [dict(id="a", type="bounds", targets=["missing"]), dict(id="b", type="bounds", targets=["emp"]), dict(id="c", type="bounds", targets=["k"])],
     lambda o: (ok(res_of(o,0)["error"]["code"] == "OBJECT_NOT_FOUND", "B10a"), ok(res_of(o,1)["error"]["code"] == "UNSUPPORTED_OBJECT_TYPE", "B10b"), ok(res_of(o,2)["ok"], "B10c")))

# ---------------- DISTANCE
P = lambda *a: dict(point=list(a)); O = lambda n: dict(object=n)
case("D1", "point-point 3-4-5", lambda: cube("c"), [dict(id="d", type="distance", a=P(0,0,0), b=P(3,4,0))], lambda o: ok(near(res_of(o,0)["result"]["distance"], 5, TOL), "D1"))
case("D2", "point outside cube: 2", lambda: cube("c"), [dict(id="d", type="distance", a=P(3,0,0), b=O("c"))],
     lambda o: (ok(near(res_of(o,0)["result"]["distance"], 2, TOL), "D2 dist"), ok(res_of(o,0)["result"]["relation"] == "point_outside", "D2 rel")))
case("D3", "point inside cube: 0.6, inside", lambda: cube("c"), [dict(id="d", type="distance", a=O("c"), b=P(0,0,.4))],
     lambda o: (ok(near(res_of(o,0)["result"]["distance"], .6, TOL), "D3 dist"), ok(res_of(o,0)["result"]["relation"] == "point_inside", "D3 rel", res_of(o,0))))
case("D4", "cube-cube gap 0.5", lambda: (cube("a"), cube("b", loc=(2.5,0,0))), [dict(id="d", type="distance", a=O("a"), b=O("b"))],
     lambda o: (ok(near(res_of(o,0)["result"]["distance"], .5, TOL), "D4 dist"), ok(res_of(o,0)["result"]["relation"] == "disjoint", "D4 rel")))
case("D5", "cube-cube face contact: distance 0, relation contact", lambda: (cube("a"), cube("b", loc=(2,0,0))), [dict(id="d", type="distance", a=O("a"), b=O("b"))],
     lambda o: (ok(near(res_of(o,0)["result"]["distance"], 0, TOL), "D5 dist"), ok(res_of(o,0)["result"]["relation"] == "contact", "D5 rel", res_of(o,0))))
case("D6", "interpenetrating cubes: surfaces_intersect", lambda: (cube("a"), cube("b", loc=(1,.3,.3))), [dict(id="d", type="distance", a=O("a"), b=O("b"))],
     lambda o: ok(res_of(o,0)["result"]["relation"] == "surfaces_intersect", "D6", res_of(o,0)))
case("D7", "skew sticks (edge-edge): 0.8", lambda: (box("s1", 10,.2,.2), box("s2", .2,10,.2, loc=(0,0,1))), [dict(id="d", type="distance", a=O("s1"), b=O("s2"))],
     lambda o: ok(near(res_of(o,0)["result"]["distance"], .8, 2e-6), "D7 edge-edge distance", res_of(o,0)))
case("D8", "nested cube: surface gap 0.75, b_inside_a", lambda: (cube("big"), cube("small", .25)), [dict(id="d", type="distance", a=O("big"), b=O("small"))],
     lambda o: (ok(near(res_of(o,0)["result"]["distance"], .75, TOL), "D8 dist"), ok(res_of(o,0)["result"]["relation"] == "b_inside_a", "D8 rel", res_of(o,0))))
case("D9", "rotated cube diagonal gap", lambda: (box("a",1,1,1), box("b",1,1,1, loc=(3,0,0), rot=(0,0,math.radians(45)))), [dict(id="d", type="distance", a=O("a"), b=O("b"))],
     lambda o: ok(near(res_of(o,0)["result"]["distance"], 3 - math.sqrt(2)/2 - .5, TOL), "D9", res_of(o,0)))
case("D10", "non-uniform scale: point (0,5,0) to y-scaled box -> 2", lambda: cube("n", scale=(1,3,1)), [dict(id="d", type="distance", a=P(0,5,0), b=O("n"))],
     lambda o: ok(near(res_of(o,0)["result"]["distance"], 2, TOL), "D10", res_of(o,0)))
case("D11", "UV spheres r=1, centres 3 apart: ~1 (vertices on sphere => 1.0 <= d <= 1.0025)", lambda: (sphere("s1", 64, 32, 1.0), sphere("s2", 64, 32, 1.0, (3,0,0))), [dict(id="d", type="distance", a=O("s1"), b=O("s2"))],
     lambda o: ok(1.0 - 1e-6 <= res_of(o,0)["result"]["distance"] <= 1.0025, "D11", res_of(o,0)), "continuous analytic = 1.0, polyhedral bound")
def d12_build():
    v = CUBE_V(1.0); f = CUBE_F[:-1]       # open box, one face removed
    mk("open", v, f); cube("inner", .25)
case("D12", "open container: enclosure undecidable (no false 'outside')", d12_build, [dict(id="d", type="distance", a=O("open"), b=O("inner"))],
     lambda o: ok(res_of(o,0)["result"]["relation"] == "disjoint_surfaces_containment_undecided", "D12", res_of(o,0)))
case("D13", "different coordinate magnitude: both objects at x=1e5", lambda: (cube("a", loc=(1e5,0,0)), cube("b", loc=(1e5+2.5,0,0))), [dict(id="d", type="distance", a=O("a"), b=O("b"))],
     lambda o: ok(near(res_of(o,0)["result"]["distance"], .5, 2e-5), "D13", res_of(o,0)))

# ---------------- RAYCAST
R = lambda origin, direction, **k: dict(type="raycast", origin=origin, direction=direction, **k)
def hit0(o, i=0): return res_of(o,i)["result"]["hits"][0]
def rq(rid, **k): return dict(id=rid, **k)
case("R1", "outside hit, normal, side", lambda: cube("c"), [rq("r", targets=["c"], **R([5,0,0],[-1,0,0]))],
     lambda o: (ok(near(hit0(o)["distance"], 4, TOL), "R1 d"), ok(vnear(hit0(o)["point"], (1,0,0), TOL), "R1 p"), ok(vnear(hit0(o)["normal"], (1,0,0), TOL), "R1 n"), ok(hit0(o)["side"] == "front", "R1 side")))
case("R2", "non-normalised direction gives the same hit and echoes unit direction", lambda: cube("c"), [rq("r", targets=["c"], **R([5,0,0],[-10,0,0]))],
     lambda o: (ok(near(hit0(o)["distance"], 4, TOL), "R2 d"), ok(vnear(res_of(o,0)["result"]["direction"], (-1,0,0), 1e-9), "R2 dir")))
case("R3", "miss", lambda: cube("c"), [rq("r", targets=["c"], **R([5,5,5],[1,0,0]))], lambda o: ok(res_of(o,0)["result"]["hits"] == [], "R3"))
case("R4", "origin inside: back side, distance 1", lambda: cube("c"), [rq("r", targets=["c"], **R([0,0,0],[1,0,0]))],
     lambda o: (ok(near(hit0(o)["distance"], 1, TOL), "R4 d"), ok(hit0(o)["side"] == "back", "R4 side"), ok(vnear(hit0(o)["normal"], (1,0,0), TOL), "R4 n")))
case("R5", "mode all: entry and exit, ordered", lambda: cube("c"), [rq("r", targets=["c"], mode="all", **R([5,0,0],[-1,0,0]))],
     lambda o: (ok([round(h["distance"],4) for h in res_of(o,0)["result"]["hits"]] == [4.0, 6.0], "R5", res_of(o,0)), ok([h["side"] for h in res_of(o,0)["result"]["hits"]] == ["front","back"], "R5 sides")))
case("R6", "max_distance: 3.5 misses, 4.5 hits", lambda: cube("c"), [rq("a", targets=["c"], max_distance=3.5, **R([5,0,0],[-1,0,0])), rq("b", targets=["c"], max_distance=4.5, **R([5,0,0],[-1,0,0]))],
     lambda o: (ok(res_of(o,0)["result"]["hits"] == [], "R6a"), ok(len(res_of(o,1)["result"]["hits"]) == 1, "R6b")), "hit exactly at max_distance is unspecified (probe1)")
case("R7", "negative scale: outward normal", lambda: cube("c", scale=(-1,1,1)), [rq("r", targets=["c"], **R([5,0,0],[-1,0,0]))],
     lambda o: (ok(vnear(hit0(o)["normal"], (1,0,0), TOL), "R7 n", hit0(o)), ok(hit0(o)["side"] == "front", "R7 side")))
case("R8", "non-uniform scale: hit at y=3, normal +y", lambda: cube("c", scale=(1,3,1)), [rq("r", targets=["c"], **R([0,10,0],[0,-1,0]))],
     lambda o: (ok(near(hit0(o)["distance"], 7, TOL), "R8 d"), ok(vnear(hit0(o)["normal"], (0,1,0), TOL), "R8 n")))
case("R9", "rotated 45deg: analytic hit and slanted normal", lambda: box("c",1,1,1, rot=(0,0,math.radians(45))), [rq("r", targets=["c"], **R([5,.1,0],[-1,0,0]))],
     lambda o: (ok(near(hit0(o)["distance"], 5 - (math.sqrt(2)/2 - .1), TOL), "R9 d", hit0(o)), ok(vnear(hit0(o)["normal"], (math.sqrt(.5), math.sqrt(.5), 0), TOL), "R9 n", hit0(o))))
case("R10", "two targets: ordering by distance, then object name", lambda: (cube("c1"), cube("c2", loc=(-4,0,0))), [rq("r", targets=["c1","c2"], mode="all", **R([5,0,0],[-1,0,0]))],
     lambda o: ok([(h["object"], round(h["distance"],3)) for h in res_of(o,0)["result"]["hits"]] == [("c1",4.0),("c1",6.0),("c2",8.0),("c2",10.0)], "R10", res_of(o,0)))
case("R11", "invalid direction / origin", lambda: cube("c"), [rq("z", targets=["c"], **R([5,0,0],[0,0,0])), rq("n", targets=["c"], **R([float("nan"),0,0],[1,0,0]))],
     lambda o: (ok(res_of(o,0)["error"]["code"] == "INVALID_ARGUMENT", "R11a"), ok(res_of(o,1)["error"]["code"] == "INVALID_ARGUMENT", "R11b")))
def r12_build(): c = cube("s"); c.modifiers.new("S", "SUBSURF").levels = 3
case("R12", "evaluated vs base hit on subsurf", r12_build, [rq("e", targets=["s"], **R([5,0,0],[-1,0,0])), rq("b", targets=["s"], geometry="base", **R([5,0,0],[-1,0,0]))],
     lambda o: (ok(near(hit0(o,0)["point"][0], .839506, 2e-5), "R12 e"), ok(near(hit0(o,1)["point"][0], 1.0, TOL), "R12 b")))
case("R13", "edge graze: deterministic (hit is reported, behaviour unspecified but stable)", lambda: cube("c"), [rq("r", targets=["c"], **R([5,1,0],[-1,0,0]))], lambda o: ok(True, ""))

# ---------------- CLOSEST POINT
CP = lambda point, **k: dict(type="closest_point", point=point, **k)
case("C1", "outside", lambda: cube("c"), [dict(id="p", target="c", **CP([3,0,.3]))],
     lambda o: (lambda r: (ok(vnear(r["point"], (1,0,.3), TOL), "C1 p", r), ok(near(r["distance"], 2, TOL), "C1 d"), ok(r["side"] == "outside", "C1 s"), ok(vnear(r["normal"], (1,0,0), TOL), "C1 n")))(res_of(o,0)["result"]))
case("C2", "inside", lambda: cube("c"), [dict(id="p", target="c", **CP([0,0,.4]))],
     lambda o: (lambda r: (ok(vnear(r["point"], (0,0,1), TOL), "C2 p", r), ok(near(r["distance"], .6, TOL), "C2 d"), ok(r["side"] == "inside", "C2 s")))(res_of(o,0)["result"]))
case("C3", "max_distance miss", lambda: cube("c"), [dict(id="p", target="c", max_distance=1.0, **CP([30,0,0]))], lambda o: ok(res_of(o,0)["result"]["found"] is False, "C3"))
case("C4", "open mesh: side unknown", lambda: mk("op", CUBE_V(), CUBE_F[:-1]), [dict(id="p", target="op", **CP([3,0,0]))], lambda o: ok(res_of(o,0)["result"]["side"] == "unknown", "C4"))
def c5_check(o):
    # independent oracle: exhaustive triangle scan in float64 (mathutils.geometry.closest_point_on_tri)
    import mathutils.geometry as G
    ob = bpy.data.objects["n"]; mw = ob.matrix_world; me = ob.data; me.calc_loop_triangles()
    worst = 0.0; rng = np.random.default_rng(3)
    for k in range(20):
        p = Vector(rng.uniform(-6, 6, 3))
        best = min(((p - Vector(G.closest_point_on_tri(p, *(mw @ me.vertices[i].co for i in t.vertices)))).length) for t in me.loop_triangles)
        r = M.measure(dict(queries=[dict(id="p", type="closest_point", target="n", point=list(p))]))["results"][0]["result"]
        worst = max(worst, abs(r["distance"] - best))
    ok(worst <= 1e-6, "C5 oracle disagreement", worst)
    RESULTS_EXTRA["C5_worst_error"] = worst
RESULTS_EXTRA = {}
case("C5", "rotated + non-uniformly scaled box vs exhaustive float64 oracle (20 random points)", lambda: box("n", 2,2,2, scale=(1,3,.5), rot=(.3,.2,.1), loc=(1,2,3)), [dict(id="p", target="n", **CP([0,0,0]))], c5_check)
case("C6", "coordinates around 1e5", lambda: cube("c", loc=(1e5,2e4,-3e4)), [dict(id="p", target="c", **CP([1e5+2.7, 2e4, -3e4]))], lambda o: ok(near(res_of(o,0)["result"]["distance"], 1.7, 2e-5), "C6", res_of(o,0)))

def c7_build():
    c = cube("r", loc=(100000.37, 0.123, 0.771), rot=(.3,.2,.1))
def c7_check(o):
    upd(); r = M.measure(dict(queries=[dict(id="p", type="closest_point", target="r", point=_c7_point())]))["results"][0]["result"]
    ok(near(r["distance"], 0.7, 1e-5), "C7 precision at 1e5 with rotation", r)
def _c7_point():
    # use the ACTUAL float32-stored transform (Blender stores locations as float32: at 1e5 the spacing is ~0.0078)
    ob = bpy.data.objects["r"]; mw = np.array(ob.matrix_world, dtype=np.float64)     # float64 arithmetic: mathutils would round to float32 again
    return list(mw @ np.array([1.7, 0.2, 0.1, 1.0]))[:3]
case("C7", "rotated cube at x=1e5 (float32 BVH precision, centring)", c7_build, [dict(id="p", target="r", **CP([0,0,0]))], c7_check, "raw float32 error ~1e-3 at this magnitude (probe5)")

case("C8", "inward-oriented closed cube: side unknown (no false 'outside' for interior points)", lambda: mk("inv", CUBE_V(), [tuple(reversed(f)) for f in CUBE_F]), [dict(id="p", target="inv", **CP([0,0,.4]))], lambda o: ok(res_of(o,0)["result"]["side"] == "unknown", "C8", res_of(o,0)))

# ---------------- INTERSECTS
IQ = lambda a, b, **k: dict(id="i", type="intersects", a=a, b=b, **k)
vol = lambda o: res_of(o,0)["result"]["volume_overlap"]; rel = lambda o: res_of(o,0)["result"]["relation"]
case("I1", "crossing cubes", lambda: (cube("a"), cube("b", loc=(1,.3,.3))), [IQ("a","b")], lambda o: (ok(rel(o) == "surfaces_intersect", "I1 rel"), ok(vol(o) == "yes", "I1 vol"), ok(res_of(o,0)["result"]["crossing_triangle_pairs"] > 0, "I1 pairs")))
case("I2", "gap 0.5", lambda: (cube("a"), cube("b", loc=(2.5,0,0))), [IQ("a","b")], lambda o: (ok(rel(o) == "disjoint", "I2"), ok(vol(o) == "no", "I2 vol"), ok(near(res_of(o,0)["result"]["gap"], .5, TOL), "I2 gap")))
case("I3", "touching faces: contact, volume overlap not excluded", lambda: (cube("a"), cube("b", loc=(2,0,0))), [IQ("a","b")], lambda o: (ok(rel(o) == "contact", "I3"), ok(vol(o) == "not_excluded", "I3 vol")))
case("I4", "contained", lambda: (cube("a"), cube("b", .25)), [IQ("a","b")], lambda o: (ok(rel(o) == "b_inside_a", "I4"), ok(vol(o) == "yes", "I4 vol"), ok(res_of(o,0)["result"]["crossing_triangle_pairs"] == 0, "I4 pairs")))
case("I5", "AABB-overlapping but disjoint plates (BVH exactness)", lambda: (box("p1",10,.1,10, rot=(0,0,math.radians(45))), box("p3",3,.1,3, rot=(0,0,math.radians(45)), loc=(3,-3,0))), [IQ("p1","p3")],
     lambda o: (ok(rel(o) == "disjoint", "I5", res_of(o,0)), ok(vol(o) == "no", "I5 vol")))
case("I6", "KNOWN LIMIT: coplanar flush overlap of equal cubes is reported as contact, not as crossing", lambda: (cube("a"), cube("b", loc=(1,0,0))), [IQ("a","b")],
     lambda o: (ok(rel(o) == "contact", "I6 rel", res_of(o,0)), ok(vol(o) == "not_excluded", "I6 vol (must NOT claim 'no')")), "documents a Nachweisluecke, see 01 section 6")
def i7_build(): mk("open", CUBE_V(), CUBE_F[:-1]); cube("b", loc=(1,.3,.3))
case("I7", "open mesh crossing: surface fact only", i7_build, [IQ("open","b")], lambda o: (ok(rel(o) == "surfaces_intersect", "I7"), ok(vol(o) == "not_applicable", "I7 vol")))
case("I8", "same object refused", lambda: cube("a"), [IQ("a","a")], lambda o: ok(res_of(o,0)["error"]["code"] == "INVALID_ARGUMENT", "I8"))
case("I9", "sub-tolerance gap treated as contact (tolerance parameter)", lambda: (cube("a"), cube("b", loc=(2.000001,0,0))), [IQ("a","b", tolerance=1e-4), dict(id="j", type="intersects", a="a", b="b", tolerance=1e-8)],
     lambda o: (ok(res_of(o,0)["result"]["relation"] == "contact", "I9a", res_of(o,0)), ok(res_of(o,1)["result"]["relation"] == "disjoint", "I9b", res_of(o,1))), "gap 1e-6 BU lies at BVH precision floor after centring")

# ---------------- ELEMENT STATS
ES = lambda t, **k: dict(id="s", type="element_stats", target=t, **k)
def er(o): return res_of(o,0)["result"]
case("E1", "cube: area 24, volume 8, closed", lambda: cube("c"), [ES("c")], lambda o: (ok(near(er(o)["surface_area"], 24, TOL), "E1 A"), ok(near(er(o)["signed_volume"], 8, TOL), "E1 V"), ok(er(o)["closed_oriented"], "E1 closed"), ok(er(o)["counts"] == dict(vertices=8, edges=12, faces=6, triangles=12), "E1 counts", er(o)["counts"]), ok(er(o)["loose_parts"] == 1, "E1 parts")))
case("E2", "non-uniform scale: world area 40, volume 12", lambda: cube("c", scale=(1,3,.5)), [ES("c")], lambda o: (ok(near(er(o)["surface_area"], 40, TOL), "E2 A", er(o)), ok(near(er(o)["signed_volume"], 12, TOL), "E2 V")))
case("E3", "negative scale: volume still +8", lambda: cube("c", scale=(-1,1,1)), [ES("c")], lambda o: (ok(near(er(o)["signed_volume"], 8, TOL), "E3 V", er(o)), ok(er(o)["closed_oriented"], "E3 closed")))
case("E4", "open box: 4 boundary edges, no volume", lambda: mk("op", CUBE_V(), CUBE_F[:-1]), [ES("op")], lambda o: (ok(er(o)["boundary_edges"] == 4, "E4 b", er(o)), ok(er(o)["signed_volume"] is None, "E4 v"), ok(er(o)["closed_oriented"] is False, "E4 c")))
def e5_build(): mk("two", CUBE_V() + [(x+5,y,z) for x,y,z in CUBE_V()], CUBE_F + [tuple(i+8 for i in f) for f in CUBE_F])
case("E5", "two loose cubes in one mesh", e5_build, [ES("two")], lambda o: (ok(er(o)["loose_parts"] == 2, "E5", er(o)), ok(near(er(o)["signed_volume"], 16, TOL), "E5 V")))
case("E6", "non-manifold edge (3 faces on one edge)", lambda: mk("nm", [(0,0,0),(1,0,0),(0,1,0),(0,-1,0),(0,0,1)], [(0,1,2),(1,0,3),(0,1,4)]), [ES("nm")], lambda o: ok(er(o)["nonmanifold_edges"] == 1, "E6", er(o)))
def e7_build(): c = cube("s"); c.modifiers.new("S", "SUBSURF").levels = 2
case("E7", "evaluated counts differ from base", e7_build, [ES("s"), dict(id="b", type="element_stats", target="s", geometry="base")], lambda o: (ok(er(o)["counts"]["vertices"] == 98, "E7 eval", er(o)), ok(res_of(o,1)["result"]["counts"]["vertices"] == 8, "E7 base")))
case("E8", "degenerate triangle counted", lambda: mk("dg", [(0,0,0),(1,0,0),(2,0,0),(0,1,0)], [(0,1,2),(0,1,3)]), [ES("dg")], lambda o: ok(er(o)["degenerate_triangles"] == 1, "E8", er(o)))
case("E9", "inward-oriented closed cube: volume -8 (sign preserved)", lambda: mk("inv", CUBE_V(), [tuple(reversed(f)) for f in CUBE_F]), [ES("inv")], lambda o: (ok(near(er(o)["signed_volume"], -8, TOL), "E9", er(o)), ok(er(o)["closed_oriented"], "E9 closed")))

# ---------------- request-level
def many(n): return [dict(id=f"q{i}", type="bounds", targets=["c"]) for i in range(n)]
reset(); cube("c"); upd()
try: M.measure(dict(queries=many(17))); ok(False, "G1 17 queries must be refused")
except M.MeasureError as e: ok(e.code == "INVALID_ARGUMENT", "G1 code")
ok(len(M.measure(dict(queries=many(16)))["results"]) == 16, "G1 16 queries ok")
try: M.measure(dict(queries=[many(1)[0], many(1)[0]])); ok(False, "G1 duplicate ID")
except M.MeasureError as e: ok(e.code == "INVALID_ARGUMENT", "G1 duplicate code")

if STAGE >= 4:
    def ray_limit_checks():
        reset()
        cube("c")
        ray = dict(id="r", type="raycast", targets=["c"], origin=[5,0,0], direction=[-1,0,0], mode="all")
        short = run(dict(queries=[dict(ray, max_hits=1)]))["results"][0]["result"]
        full = run(dict(queries=[dict(ray, max_hits=2)]))["results"][0]["result"]
        assert short["truncated"] and len(short["hits"]) == 1
        assert not full["truncated"] and len(full["hits"]) == 2
        from unittest.mock import patch
        with patch.object(M, "BVH_FACE_LIMIT", 5):
            out = run(dict(queries=[dict(id="b", type="bounds", targets=["c"]), ray]))
            assert out["results"][0]["ok"]
            assert out["results"][1]["error"]["code"] == "BUDGET_EXCEEDED"
    ray_limit_checks()

if STAGE >= 5:
    def pair_limit_checks():
        from unittest.mock import patch

        reset()
        cube("a")
        cube("b", loc=(0, 0, 5))
        upd()
        pair = IQ("a", "b")
        scalar = dict(id="point", type="distance", a=P(0, 0, 0), b=P(0, 0, 1))
        with patch.object(M, "PAIR_FACE_LIMIT", 11), patch.object(M, "_chosen_mesh",
                                                                  side_effect=AssertionError):
            rows = run(dict(queries=[pair, scalar]))["results"]
            assert rows[0]["error"]["code"] == "BUDGET_EXCEEDED"
            assert rows[0]["error"]["message"].startswith("Source meshes")
            assert rows[1]["result"]["distance"] == 1

        # Evaluated growth must be checked even if the source meshes fit.
        bpy.data.objects["a"].modifiers.new("Shell", "SOLIDIFY")
        upd()
        with patch.object(M, "PAIR_FACE_LIMIT", 12):
            rows = run(dict(queries=[pair, scalar]))["results"]
            assert rows[0]["error"]["code"] == "BUDGET_EXCEEDED"
            assert rows[0]["error"]["message"].startswith("Snapshot meshes")
            assert rows[1]["ok"]

        with patch.object(M, "PAIR_SECONDS", 0), patch.object(M, "_chosen_mesh",
                                                              side_effect=AssertionError):
            rows = run(dict(queries=[pair, scalar]))["results"]
            assert rows[0]["error"]["code"] == "BUDGET_EXCEEDED"
            assert "time budget" in rows[0]["error"]["message"]
            assert rows[1]["ok"]

    pair_limit_checks()

    def open_multishell_fixture():
        reset()
        vertices, faces = [], []
        # 500 disconnected open strips, 38 triangles and 40 boundary edges each.
        for strip in range(500):
            offset = len(vertices)
            x, y = 22 * (strip % 25), 3 * (strip // 25)
            for column in range(20):
                vertices.extend(((x + column, y, 0), (x + column, y + 1, 0)))
            for column in range(19):
                a = offset + 2 * column
                faces.extend(((a, a + 2, a + 3), (a, a + 3, a + 1)))
        mk("Open strips", vertices, faces)
        cube("Crossing", 0.21, loc=(0.37, 0.39, 0.06))
        cube("Separated", 0.21, loc=(0.37, 0.39, 3.0))
        upd()
        queries = [
            dict(id="bounds", type="bounds", targets=["Open strips"]),
            ES("Open strips"),
            rq("ray", targets=["Open strips"], **R([.4,.4,2], [0,0,-1])),
            dict(id="near", target="Open strips", **CP([.4,.4,2])),
            dict(id="distance", type="distance", a=P(.4,.4,2), b=O("Open strips")),
            IQ("Open strips", "Crossing") | {"id": "cross"},
            IQ("Open strips", "Separated") | {"id": "apart"},
        ]
        before = fingerprint()
        first = run(dict(queries=queries))
        assert first == run(dict(queries=queries)) and fingerprint() == before
        assert all(row["ok"] for row in first["results"]), first["results"]
        bounds, stats, ray, nearest, distance, crossing, apart = [row["result"] for row in first["results"]]
        assert bounds["objects"][0]["min"] == [0, 0, 0]
        assert stats["counts"]["triangles"] == 19_000 and stats["boundary_edges"] == 20_000
        assert stats["loose_parts"] == 500 and not stats["closed_oriented"]
        assert near(ray["hits"][0]["distance"], 2, TOL)
        assert nearest["side"] == "unknown" and near(nearest["distance"], 2, TOL)
        assert distance["relation"] == "point_side_unknown" and near(distance["distance"], 2, TOL)
        assert crossing["surfaces_cross"] and crossing["volume_overlap"] == "not_applicable", crossing
        assert apart["relation"] == "disjoint_surfaces_containment_undecided", apart
        assert apart["volume_overlap"] == "not_excluded" and near(apart["gap"], 2.79, TOL), apart
        RESULTS_EXTRA["open_multishell"] = {
            "triangles": stats["counts"]["triangles"], "boundary_edges": stats["boundary_edges"],
            "shells": stats["loose_parts"], "queries": len(queries),
            "crossing": crossing["volume_overlap"], "separated": apart["volume_overlap"],
        }
    open_multishell_fixture()

    # A one-point containment test would classify the whole mesh by its first shell.
    reset()
    inner = CUBE_V(.25)
    outer = [(x + 3, y, z) for x, y, z in inner]
    mk("Mixed shells", inner + outer, CUBE_F + [tuple(index + 8 for index in face) for face in CUBE_F])
    cube("Container")
    out = run(dict(queries=[IQ("Mixed shells", "Container")]))["results"][0]["result"]
    assert out["relation"] == "disjoint_surfaces_containment_undecided", out
    assert out["volume_overlap"] == "not_excluded", out

summary = dict(blender=bpy.app.version_string, stage=STAGE, total=len(RESULTS),
               passed=sum(result["passed"] for result in RESULTS), failures=FAILS, extra=RESULTS_EXTRA)
if OUT is not None:
    OUT.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
print("SUMMARY", summary["passed"], "/", summary["total"], "failures:", len(FAILS))
if FAILS:
    for failure in FAILS:
        print(failure["msg"], failure.get("ctx"))
    raise AssertionError("Measure vectors failed")
