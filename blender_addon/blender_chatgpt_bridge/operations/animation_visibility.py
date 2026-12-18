"""Derived, constant visibility curves on renderable descendants. No handlers."""
from bisect import bisect_right

from .. import budgets
from ..animation_validation import require
from ..protocol import BridgeError

PARTS = {"MESH","CURVE","FONT"}
PATHS = ("hide_render","hide_viewport")


def managed(o):
    from .animation import signature
    ad = o.animation_data
    a = ad.action if ad else None
    if not a or "mcp_inherited" not in a:
        return False
    if (o.type not in PARTS or a.library or a.users != 1 or ad.drivers or ad.nla_tracks
            or not a.name.startswith("mcp.") or len(a.slots) != 1 or ad.action_slot != a.slots[0]
            or len(a.layers) != 1 or len(a.layers[0].strips) != 1 or a.get("mcp_signature") != signature(a)):
        return False
    bag = a.layers[0].strips[0].channelbag(ad.action_slot)
    return bool(bag and len(bag.fcurves) == 2 and {f.data_path for f in bag.fcurves} == set(PATHS)
                and all(not f.modifiers for f in bag.fcurves))


def combined(sources):
    # A descendant is visible only when every controlling ancestor is visible.
    curves = [([k["frame"] for k in keys],[k["value"] for k in keys]) for keys in sources]
    result = []
    for f in sorted({f for frames,_ in curves for f in frames}):
        visible = all(values[max(0,bisect_right(frames,f)-1)] for frames,values in curves)
        if not result or result[-1][1] != visible:
            result.append((f,visible))
    return result


def write_curves(action, bag, derived):
    fingerprint, initial, points, had_data = derived
    action["mcp_inherited"] = fingerprint
    action["mcp_initial"] = int(initial[0])+2*int(initial[1])
    action["mcp_had_data"] = had_data
    for path, hidden in zip(PATHS,initial):
        fc = bag.fcurves.new(path,index=0)
        for frame, visible in points:
            fc.keyframe_points.insert(frame,int(hidden or not visible)).interpolation = "CONSTANT"
        fc.update()


def update(j,o,points):
    from .animation import bind, digest
    ad = o.animation_data
    old = ad.action if ad else None
    inherited = old and "mcp_inherited" in old
    require(not o.library and not o.override_library and (managed(o) if inherited else
            not ad or not (old or ad.drivers or ad.nla_tracks)),
            f"Cannot replace foreign animation on {o.name}.","ANIMATION_FOREIGN")
    fingerprint = digest(points)
    if inherited and old["mcp_inherited"] == fingerprint:
        return
    before = o.hide_render, o.hide_viewport
    bits = old["mcp_initial"] if inherited else 0
    initial = (bool(bits & 1),bool(bits & 2)) if inherited else before
    had_data = bool(old["mcp_had_data"]) if inherited else bool(ad)

    def restore():
        o.hide_render,o.hide_viewport = before

    j.rollback_with(o.name,restore)
    derived = (fingerprint,initial,points,had_data) if points else None
    bind(j,o,{},[],derived)
    if not points:
        if not had_data:
            o.animation_data_clear()
        o.hide_render,o.hide_viewport = initial


def sync(j,s):
    from .animation import tracks
    sources = {}
    for o in s.objects:
        if o.type == "EMPTY" and o.animation_data:
            data = tracks(o)
            if data and "visible" in data:
                sources[o] = data["visible"]["keys"]
    cache = {}
    for o in s.objects:
        if o.type not in PARTS:
            continue
        budgets.check()
        chain = []
        p = o.parent
        while p:
            if p in sources:
                chain.append(p)
            p = p.parent
        ad = o.animation_data
        if not chain and not (ad and ad.action and "mcp_inherited" in ad.action):
            continue
        # The child's visibility is rewritten: refuse when another scene shares it.
        from ..scene_scope import ensure_unshared
        ensure_unshared(o, action="update the inherited visibility of")
        key = tuple(chain)
        if key not in cache:
            cache[key] = combined([sources[p] for p in chain])
        update(j,o,cache[key])
