"""Native driver and Child Of relationships for H11 carriers."""
import json
from .. import budgets
from ..animation_validation import AXES, require, validate_op

REVERSE = {v:k for k,v in AXES.items()}
PATHS = {p+"."+"xyz"[i]:k for k,(p,i) in AXES.items()}


def couplings(o):
    result = {}
    if not o.animation_data:
        return result
    for fc in o.animation_data.drivers:
        d = fc.driver
        ch = REVERSE.get((fc.data_path, fc.array_index))
        if (not ch or d.type != "SUM" or len(d.variables) != 1 or d.variables[0].name != "mcp_link"
                or d.variables[0].type != "SINGLE_PROP" or len(fc.modifiers) != 1 or fc.mute):
            return None
        t = d.variables[0].targets[0]
        m = fc.modifiers[0]
        if (not t.id or t.data_path not in PATHS or m.type != "GENERATOR" or m.poly_order != 1
                or m.mode != "POLYNOMIAL" or m.mute):
            return None
        result[ch] = dict(type="couple", target=o.name, channel=ch, source=t.id.name,
                          source_channel=PATHS[t.data_path], offset=m.coefficients[0], factor=m.coefficients[1])
    return result


def ensure_path(source, target, depth=0, seen=()):
    require(source != target and source not in seen and depth <= 4, "Circular or deep coupling.", "COUPLING_CYCLE")
    if source.parent:
        ensure_path(source.parent, target, depth, seen+(source,))
    for c in source.constraints:
        if getattr(c, "target", None):
            ensure_path(c.target, target, depth, seen+(source,))
    if source.animation_data:
        for fc in source.animation_data.drivers:
            for v in fc.driver.variables:
                for t in v.targets:
                    if t.id and t.id.id_type == "OBJECT":
                        ensure_path(t.id, target, depth+1, seen+(source,))


def add_driver(o, source, op):
    fc = o.driver_add(*AXES[op["channel"]])
    fc.driver.type = "SUM"
    var = fc.driver.variables.new()
    var.name, var.type = "mcp_link", "SINGLE_PROP"
    path, index = AXES[op["source_channel"]]
    var.targets[0].id = source
    var.targets[0].data_path = path+"."+"xyz"[index]
    mod = fc.modifiers[0] if fc.modifiers else fc.modifiers.new("GENERATOR")
    mod.mode = "POLYNOMIAL"
    mod.poly_order = 1
    mod.coefficients = (op["offset"], op["factor"])
    o.update_tag()


def couple(j, s, op):
    from .animation import carrier, tracks
    o = carrier(s, op["target"])
    links = couplings(o)
    data = tracks(o)
    require(links is not None and data is not None and not o.library and not o.constraints,
            "Foreign animation.", "ANIMATION_FOREIGN")
    ch = op["channel"]
    prior = links.get(ch)
    if op["type"] == "uncouple":
        require(prior, "No such coupling.")
        source = carrier(s, prior["source"])
        j.rollback_with(o.name, lambda: add_driver(o, source, prior))
        o.driver_remove(*AXES[ch])
        return prior
    require(not prior and ch not in data, "Channel in use.", "ANIMATED_CHANNEL")
    source = carrier(s, op["source"])
    ensure_path(source, o, 1)
    had = bool(o.animation_data)
    path, idx = AXES[ch]
    value = getattr(o,path)[idx]

    def undo():
        o.driver_remove(path, idx)
        if not had:
            o.animation_data_clear()
        getattr(o,path)[idx] = value

    j.rollback_with(o.name, undo)
    add_driver(o, source, op)
    for obj in s.objects:
        if obj.animation_data and obj.animation_data.drivers and couplings(obj):
            ensure_path(obj, None)


def transfers(o):
    ad = o.animation_data
    if not ad or not ad.action or "mcp_transfers" not in ad.action:
        return []
    ops = json.loads(ad.action["mcp_transfers"])
    require(isinstance(ops,list) and len(ops) == len(o.constraints) <= 64, "Changed constraints.", "ANIMATION_FOREIGN")
    for op, c in zip(ops,o.constraints):
        validate_op(op)
        require(op["type"] == "handover" and c.type == "CHILD_OF" and c.name.startswith("mcp.")
                and c.target and c.target.name == op["to"] and op["carrier"] == o.name,
                "Changed handover.", "ANIMATION_FOREIGN")
    return ops


def add_switches(bag, o, ops):
    for i, (op,c) in enumerate(zip(ops,o.constraints)):
        fc = bag.fcurves.new(c.path_from_id("influence"))
        points = [(op["frame"]-1,0), (op["frame"],1)]
        if i+1 < len(ops):
            points.append((ops[i+1]["frame"],0))
        for f,v in points:
            fc.keyframe_points.insert(f,v).interpolation = "CONSTANT"
        fc.update()


def unscaled(o):
    """Child Of inverses are calibrated only for rigid transforms."""
    from .animation import tracks
    from ..animation_validation import SCALE
    while o:
        data = tracks(o)
        require(data is not None and not SCALE.keys() & data.keys()
                and all(abs(x-1) <= 1e-6 for x in (*o.scale, *o.delta_scale, *o.matrix_world.to_scale())),
                f"Scaled or externally animated handover chain at {o.name}.", "UNSUPPORTED_CHANNEL")
        o = o.parent


def handover(j, s, op):
    from .animation import carrier, tracks, bind
    o, target = carrier(s, op["carrier"]), carrier(s, op["to"])
    data = tracks(o)
    require(data is not None, f"Foreign animation on {o.name}.", "ANIMATION_FOREIGN")
    ops = transfers(o)
    require(data is not None and not o.parent and not o.library and len(o.constraints) == len(ops),
            "Use an independent carrier.", "ANIMATION_FOREIGN")
    require((ops[-1]["frame"] if ops else s.frame_start) < op["frame"] <= s.frame_end,
            "Append handovers in frame order.", "TIMELINE_CONFLICT")
    unscaled(o)
    unscaled(target)
    ensure_path(target, o)
    c = o.constraints.new("CHILD_OF")
    c.name = "mcp."+str(op["frame"])
    name = c.name
    j.rollback_with(o.name, lambda: o.constraints.remove(o.constraints[name]))
    c.target = target
    c.influence = 0
    bind(j,o,data,ops+[op])


def remove_last(j,s,op):
    from .animation import carrier, tracks, bind
    o = carrier(s, op["carrier"])
    data = tracks(o)
    require(data is not None and not o.library and not o.override_library,
            f"Foreign animation on {o.name}.", "ANIMATION_FOREIGN")
    ops = transfers(o)
    require(ops, "No handover to remove.")
    previous = ops.pop()
    c = o.constraints[-1]
    name, target, inv, weight = c.name, c.target, c.inverse_matrix.copy(), c.influence

    def undo():
        restored = o.constraints.new("CHILD_OF")
        restored.name, restored.target = name, target
        restored.inverse_matrix, restored.influence = inv, weight

    j.rollback_with(name,undo)
    o.constraints.remove(c)
    bind(j,o,data,ops)
    return previous


def delta(a,b):
    q = a.to_quaternion().rotation_difference(b.to_quaternion())
    import math
    return dict(position_m=(a.translation-b.translation).length,
                angle_rad=2*math.atan2(math.sqrt(q.x*q.x+q.y*q.y+q.z*q.z),abs(q.w)))


def refresh(j,s):
    import bpy
    from mathutils import Matrix, Vector, Euler
    from .animation import restore_time, tracks
    report = []
    with restore_time(s):
        for o in s.objects:
            if not o.constraints or not o.animation_data or not o.animation_data.action or "mcp_transfers" not in o.animation_data.action:
                continue
            if tracks(o) is None:
                continue
            # The handover rewrites the constraint's inverse matrix on this object.
            from ..scene_scope import ensure_unshared
            ensure_unshared(o, action="refresh the handover of")
            prior = None
            for op,c in zip(transfers(o),o.constraints):
                budgets.check()
                unscaled(o)
                unscaled(c.target)
                f = op["frame"]
                require(s.frame_start < f <= s.frame_end,"Transfer outside timeline.","TIMELINE_CONFLICT")
                s.frame_set(f-1)
                before = o.matrix_world.copy()
                s.frame_set(f)
                basis = o.matrix_basis.copy()
                world = prior.target.matrix_world @ prior.inverse_matrix @ basis if prior else basis
                local = c.target.matrix_world.inverted() @ world
                if "local_pose" in op:
                    p = op["local_pose"]
                    local = Matrix.LocRotScale(Vector(p["location"]),Euler(p["rotation_euler"]),Vector((1,1,1)))
                old = c.inverse_matrix.copy()
                j.rollback_with(c.name,lambda c=c,old=old: setattr(c,"inverse_matrix",old))
                c.inverse_matrix = local @ basis.inverted()
                bpy.context.view_layer.update()
                at = o.matrix_world.copy()
                gap = delta(world,at)
                require(max(gap.values()) <= 1e-5, "Transfer changes pose.", "HANDOVER_DISCONTINUITY")
                s.frame_set(min(f+1,s.frame_end))
                report.append(dict(carrier=o.name, frame=f, handover_gap_m=gap["position_m"],
                                   before=delta(before,at), at=gap, after=delta(at,o.matrix_world)))
                prior = c
    return report
