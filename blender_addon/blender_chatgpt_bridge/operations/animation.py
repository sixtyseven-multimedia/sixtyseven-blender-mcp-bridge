"""Bounded carrier animation. Only the fixed paths below are writable."""
import hashlib
import json
from contextlib import contextmanager

from .. import budgets
from ..animation_validation import AXES, require, validate_op
from ..protocol import BridgeError
from ..revision import object_revision
from ..transaction import Journal
from . import animation_links as links, animation_stage as staging, animation_visibility as visibility
from ..animation_validation import STAGING, SCALE


def timeline(s):
    return dict(frame_start=s.frame_start, frame_end=s.frame_end, fps=s.render.fps,
                fps_base=s.render.fps_base, at_rest_frame=s.frame_current == s.frame_start and not s.frame_subframe)


def require_rest():
    try:
        import bpy
    except ImportError:
        return
    scene = bpy.context.scene
    if timeline(scene)["at_rest_frame"]:
        return
    for o in scene.objects:
        for owner in (o, *staging.owners(o)):
            ad = owner.animation_data
            if (o.get("mcp_look") or ad and (ad.action and "mcp_signature" in ad.action
                    or any(v.name == "mcp_link" for fc in ad.drivers for v in fc.driver.variables))):
                raise BridgeError("NOT_AT_REST_FRAME", "Use return_to_rest before writing.", status=409)


@contextmanager
def restore_time(s):
    frame, sub, camera = s.frame_current, s.frame_subframe, s.camera
    try:
        yield
    finally:
        s.frame_set(frame, subframe=sub)
        s.camera = camera


def guard(obj, duplicate=False):
    ad = obj.animation_data
    if ((ad and (ad.action or ad.drivers or ad.nla_tracks)) or obj.constraints or
            duplicate and (obj.get("mcp_carrier") or getattr(obj.data, "animation_data", None))):
        raise BridgeError("ANIMATED_CHANNEL", "Edit the animation on the carrier.", status=409)


def protect(obj):
    import bpy
    for other in bpy.data.objects:
        if other == obj:
            continue
        if other.parent == obj or any(getattr(c, "target", None) == obj for c in other.constraints):
            raise BridgeError("REFERENCED_BY_ANIMATION", "Detach dependants first.")
        ad = other.animation_data
        if ad and any(t.id == obj for fc in ad.drivers for v in fc.driver.variables for t in v.targets):
            raise BridgeError("REFERENCED_BY_ANIMATION", "A driver references this object.")
    for group in (bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.node_groups,
                  bpy.data.worlds, bpy.data.scenes, bpy.data.meshes, bpy.data.shape_keys):
        for block in group:
            for owner in (block, getattr(block, "node_tree", None)):
                ad = getattr(owner, "animation_data", None)
                if ad and any(t.id == obj for fc in ad.drivers for v in fc.driver.variables for t in v.targets):
                    raise BridgeError("REFERENCED_BY_ANIMATION", "A driver references this object.")


def protect_rename(obj):
    import bpy
    for other in bpy.data.objects:
        ad = other.animation_data
        if ad and ad.action and "mcp_transfers" in ad.action and (
                other == obj or any(getattr(c, "target", None) == obj for c in other.constraints)):
            raise BridgeError("REFERENCED_BY_ANIMATION", f"Remove handovers before renaming {obj.name}.")


def find(s, name, mutate=True):
    o = s.objects.get(name)
    require(o is not None, "Missing animation target.", "OBJECT_NOT_FOUND")
    if mutate:
        # An object linked into several scenes would change animation in the other scenes too.
        from ..scene_scope import ensure_unshared
        ensure_unshared(o, action="animate")
    return o


def carrier(s, name):
    o = find(s, name)
    require(o.type == "EMPTY" and o.rotation_mode == "XYZ", "Use an XYZ Empty carrier.", "UNSUPPORTED_CHANNEL")
    return o


def matrix(m):
    return [list(row) for row in m]


def pose(o):
    return dict(location=list(o.location), rotation_euler=list(o.rotation_euler), scale=list(o.scale),
                local_matrix=matrix(o.matrix_local), world_matrix=matrix(o.matrix_world),
                world_location=list(o.matrix_world.translation), visible=not o.hide_render)


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def signature(action):
    return digest([(fc.data_path, fc.array_index, fc.mute,
                    [(list(k.co), k.interpolation, k.easing) for k in fc.keyframe_points],
                    [(m.type, m.mute, getattr(m, "mode_after", None), getattr(m,"mode_before",None)) for m in fc.modifiers])
                   for layer in action.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves])


def tracks(o):
    ad = o.animation_data
    if not ad:
        return {}
    a = ad.action
    if (ad.nla_tracks or links.couplings(o) is None or a and (a.library or a.users != 1 or not a.name.startswith("mcp.")
            or len(a.slots) != 1 or ad.action_slot != a.slots[0] or a.get("mcp_signature") != signature(a))):
        return None
    if not a:
        return {}
    try:
        if "mcp_transfers" in a:
            links.transfers(o)
        ops = json.loads(a["mcp_keys"])
        if not isinstance(ops, list) or len(ops) > 256:
            return None
        for op in ops:
            validate_op(op)
            if op["type"] != "set_channel":
                return None
            prefix = {"LIGHT":"light.", "CAMERA":"camera.", "NODETREE":"emission."}.get(o.id_type)
            if prefix and not op["channel"].startswith(prefix):
                return None
            if (op["channel"] in STAGING) == (o.id_type == "OBJECT"):
                return None
        return {op["channel"]: op for op in ops}
    except (ValueError, KeyError, TypeError, BridgeError):
        return None


def inventory(s, *, cancellable=True):
    rows = []
    for o in sorted(s.objects, key=lambda x: x.name):
        if cancellable:
            budgets.check()
        data = tracks(o)
        row = dict(name=o.name, carrier=o.type == "EMPTY", parent=o.parent.name if o.parent else None,
                   channels=list((data or {}).values()), foreign=data is None,
                   values=staging.values(o),
                   look_at=[dict(target=c.target.name, up=c.up_axis[-1]) for c in o.constraints
                            if c.type == "TRACK_TO" and c.target],
                   couplings=list((links.couplings(o) or {}).values()),
                   handovers=links.transfers(o) if data is not None else [],
                   constraints=[(c.type, c.name, getattr(getattr(c, "target", None), "name", None)) for c in o.constraints],
                   **pose(o))
        for owner in staging.owners(o):
            keys = tracks(owner)
            if keys is None:
                row["foreign"] = True
            else:
                row["channels"].extend(keys.values())
        if o.constraints:
            row["inverses"] = [matrix(c.inverse_matrix) for c in o.constraints if c.type == "CHILD_OF"]
        if row["foreign"]:
            row["warning"] = f"ANIMATION_FOREIGN: {o.name}"
        if data is None and o.animation_data.action:
            row["foreign_action"] = signature(o.animation_data.action)
        rows.append(row)
    return rows, digest([timeline(s), rows])


def get_animation(args, context):
    import bpy
    bpy.context.view_layer.update()
    s = bpy.context.scene
    rows, rev = inventory(s)
    offset = args.get("offset", 0)
    if "targets" in args:
        rows = [r for r in rows if r["name"] in args["targets"]]
    return dict(animation_revision=rev, **timeline(s), total=len(rows), offset=offset,
                objects=rows[offset:offset+args.get("limit", 32)],
                warnings=["ANIMATION_FOREIGN"] if any(r["foreign"] for r in rows) else [])


def check_revision(s, args):
    import bpy
    bpy.context.view_layer.update()
    require(inventory(s)[1] == args["expected_animation_revision"], "Animation changed.", "REVISION_CONFLICT")


def bind(j, owner, data, switches=None, derived=None):
    import bpy
    ad = owner.animation_data
    old = ad.action if ad else None
    slot = ad.action_slot if ad else None
    new = None
    if switches is None:
        switches = links.transfers(owner)
    if data or switches or derived:
        new = bpy.data.actions.new("mcp."+owner.name)
        j.rollback_with(new.name, lambda: bpy.data.actions.remove(new))
        target = new.slots.new(id_type=owner.id_type, name=owner.name)
        bag = new.layers.new("Motion").strips.new(type="KEYFRAME").channelbag(target, ensure=True)
        for channel, op in data.items():
            visible = channel == "visible"
            paths = [("hide_render", 0), ("hide_viewport", 0)] if visible else [staging.path(owner,channel) if channel in STAGING else (SCALE if channel in SCALE else AXES)[channel]]
            for path, index in paths:
                fc = bag.fcurves.new(path, index=index)
                for key in op["keys"]:
                    value = key["value"]
                    k = fc.keyframe_points.insert(key["frame"], 1-value if visible else value)
                    ease = "constant" if visible else key.get("ease", "linear")
                    k.interpolation = "SINE" if ease.startswith("ease") else ease.upper()
                    if k.interpolation == "SINE":
                        k.easing = ease.upper()
                if op.get("repeat") == "continue":
                    cycles = fc.modifiers.new("CYCLES")
                    cycles.mode_before = "NONE"
                    cycles.mode_after = "REPEAT_OFFSET"
                fc.update()
        if derived:
            visibility.write_curves(new,bag,derived)
        if "visible" in data:
            new["mcp_rest_hidden"] = (old.get("mcp_rest_hidden") if old and "mcp_rest_hidden" in old
                                      else int(owner.hide_render)+2*int(owner.hide_viewport))
        if switches:
            links.add_switches(bag, owner, switches)
            new["mcp_transfers"] = json.dumps(switches)
        new["mcp_keys"] = json.dumps(list(data.values()))
        new["mcp_signature"] = signature(new)

    def restore():
        if not ad:
            owner.animation_data_clear()
        else:
            current = owner.animation_data_create()
            current.action = old
            if old:
                current.action_slot = slot

    j.rollback_with(owner.name, restore)
    current = owner.animation_data_create()
    current.action = new
    if old and "mcp_rest_hidden" in old and "visible" not in data:
        bits = old["mcp_rest_hidden"]
        owner.hide_render,owner.hide_viewport = bool(bits & 1),bool(bits & 2)
    if new:
        current.action_slot = target
    if old:
        j.cleanup_after_commit(old.name, lambda: bpy.data.actions.remove(old) if not old.users else None)


def attachment_revision(o):
    if o.type == "MESH":
        return object_revision(o)
    from .typography import _revision
    require(o.type in ("CURVE","FONT"), "Expected mesh, text or curve.")
    data = o.data
    payload = [_revision(o), o.parent.name if o.parent else None, matrix(o.matrix_parent_inverse),
               matrix(o.matrix_basis), data.name, data.bevel_mode, data.twist_mode,
               [(m.name, m.type, m.show_viewport) for m in o.modifiers]]
    if o.type == "CURVE":
        for spline in data.splines:
            budgets.check()
            payload.append([spline.type, spline.order_u, spline.use_endpoint_u, spline.use_bezier_u,
                            [(list(p.co),p.radius,p.tilt) for p in spline.points],
                            [(p.handle_left_type,p.handle_right_type) for p in spline.bezier_points]])
    else:
        payload.append([data.font_bold.name if data.font_bold else None,
                        [(f.use_bold, f.use_italic, f.material_index) for f in data.body_format]])
    return digest(payload)


def reparent(j, o, p):
    import bpy
    from mathutils import Matrix
    if not visibility.managed(o) or o.constraints:
        guard(o)
    node = p
    while node:
        require(node != o, "Parent cycle.", "COUPLING_CYCLE")
        node = node.parent
    bpy.context.view_layer.update()
    parent, inv = o.parent, o.matrix_parent_inverse.copy()
    attrs = {k: getattr(o,k).copy() for k in ("location","rotation_euler","rotation_quaternion","scale")}
    angle = tuple(o.rotation_axis_angle)
    world = o.matrix_world.copy()

    def undo():
        o.parent, o.matrix_parent_inverse = parent, inv
        for k, v in attrs.items():
            setattr(o, k, v)
        o.rotation_axis_angle = angle

    j.rollback_with(o.name, undo)
    o.parent = p
    # Keep the original basis to avoid decomposing text rotations or non-uniform scale.
    if p:
        o.matrix_parent_inverse = p.matrix_world.inverted()
        if parent:
            o.matrix_parent_inverse = o.matrix_parent_inverse @ world @ o.matrix_basis.inverted()
    else:
        o.matrix_parent_inverse = Matrix.Identity(4)
        if o.matrix_basis != world:
            o.matrix_world = world
    bpy.context.view_layer.update()
    require(all(abs(a-b) <= .00001 for x,y in zip(o.matrix_world, world) for a,b in zip(x,y)),
            "Cannot preserve world transform.", "HANDOVER_DISCONTINUITY")


def set_time(s, start, end, fps, base):
    s.frame_start, s.frame_end = start, end
    s.render.fps, s.render.fps_base = fps, base
    s.frame_set(start)


def apply(j, s, op, deleted):
    import bpy
    kind = op["type"]
    if kind == "remove_look_at":
        return staging.remove_look(j,s,op)
    if kind == "remove_handover":
        return links.remove_last(j,s,op)
    if kind == "look_at":
        return staging.look_at(j,s,op)
    if op.get("channel") in STAGING:
        return staging.edit(j,s,op)
    if kind in ("couple", "uncouple"):
        return links.couple(j,s,op)
    if kind == "handover":
        return links.handover(j,s,op)
    if kind == "set_timeline":
        before = (s.frame_start, s.frame_end, s.render.fps, s.render.fps_base)
        j.rollback_with("timeline", lambda: set_time(s, *before))
        set_time(s, op["frame_start"], op["frame_end"], op["fps"], 1)
    elif kind == "create_carrier":
        require(not bpy.data.objects.get(op["name"]), "Name in use.")
        o = bpy.data.objects.new(op["name"], None)
        j.rollback_with(o.name, lambda: bpy.data.objects.remove(o, do_unlink=True))
        s.collection.objects.link(o)
        o["mcp_carrier"] = True
        o.location = op["location"]
        o.rotation_euler = op.get("rotation_euler", (0, 0, 0))
        if "parent" in op:
            require(op["name"] != op["parent"], "Parent cycle.", "COUPLING_CYCLE")
            o.parent = carrier(s, op["parent"])
    elif kind == "delete_carrier":
        o = carrier(s, op["name"])
        require(o.get("mcp_carrier") and not o.library and len(o.users_scene) == 1, "Foreign carrier.", "ANIMATION_FOREIGN")
        protect(o)
        guard(o)
        deleted.add(o.name)
        j.cleanup_after_commit(o.name, lambda: bpy.data.objects.remove(o, do_unlink=True))
    elif kind in ("attach", "detach"):
        o = find(s, op["object"]["name"])
        require(o.type in ("MESH","FONT","CURVE") and o.mode == "OBJECT" and not o.library and not o.override_library, "Use a local mesh, text or curve in Object Mode.")
        require(attachment_revision(o) == op["object"]["expected_object_revision"], "Object changed.", "REVISION_CONFLICT")
        reparent(j, o, carrier(s, op["carrier"]) if kind == "attach" else None)
    else:
        o = find(s, op["target"])
        if op["channel"] in SCALE:
            require(o.type == "EMPTY", "Scale requires an Empty carrier.", "UNSUPPORTED_CHANNEL")
        if o.type not in ("CAMERA","LIGHT"):
            o = carrier(s,op["target"])
        data = tracks(o)
        aiming = (o.type == "CAMERA" and len(o.constraints) == 1 and o.constraints[0].name == "mcp.look_at"
                  and o.constraints[0].type == "TRACK_TO" and op["channel"].startswith("location."))
        require(data is not None and not o.library and not o.override_library and (aiming or len(o.constraints) == len(links.transfers(o))),
                "Foreign animation.", "ANIMATION_FOREIGN")
        require(op["channel"] not in links.couplings(o), "Channel is coupled.", "ANIMATED_CHANNEL")
        previous = data.pop(op["channel"], None)
        if kind == "set_channel":
            data[op["channel"]] = op
        else:
            require(previous, "Missing channel.")
        before = o.location.copy(), o.rotation_euler.copy(), o.hide_viewport, o.hide_render, o.scale.copy()
        saved_scale = {}
        if o.animation_data and o.animation_data.action:
            old = o.animation_data.action
            saved_scale = {ch: old.get("rest_"+ch, o.scale[idx]) for ch, (_,idx) in SCALE.items()
                           if ch in data or (previous and previous["channel"] == ch)}

        def restore():
            o.location, o.rotation_euler, o.hide_viewport, o.hide_render, o.scale = before

        j.rollback_with(o.name, restore)
        bind(j, o, data)
        for ch, (_,idx) in SCALE.items():
            if ch in data:
                o.animation_data.action["rest_"+ch] = saved_scale.get(ch,before[-1][idx])
            elif previous and previous["channel"] == ch:
                o.scale[idx] = saved_scale[ch]
        return previous


def edit_animation(args, context):
    import bpy
    s = bpy.context.scene
    dry = args.get("validate_only", False)
    if args["ops"] == [{"type":"return_to_rest"}]:
        check_revision(s,args)
        if not dry:
            s.frame_set(s.frame_start)
        return dict(validate_only=dry, animation_revision=inventory(s,cancellable=False)[1], **timeline(s))
    require_rest()
    check_revision(s, args)
    original = s.frame_current, s.frame_subframe
    committed = False
    previous, deleted = [], set()
    i = 0
    camera = s.camera
    try:
        with Journal() as j:
            for i, op in enumerate(args["ops"]):
                budgets.check()
                require(op["type"] != "return_to_rest", "Use return_to_rest alone.")
                require(not deleted.intersection(op.get(k) for k in ("parent", "carrier", "target", "name", "source", "to")),
                        "Carrier already deleted.")
                if op["type"] == "set_channel":
                    require(all(s.frame_start <= k["frame"] <= s.frame_end for k in op["keys"]),
                            "Keys outside timeline.", "TIMELINE_CONFLICT")
                previous.append(apply(j, s, op, deleted))
                bpy.context.view_layer.update()
            s.frame_set(s.frame_start)
            if any(op.get("channel") == "visible" or op["type"] in ("attach","detach") for op in args["ops"]):
                visibility.sync(j,s)
                s.frame_set(s.frame_start)
            reports = links.refresh(j,s)
            rows, _ = inventory(s)
            channels = list({digest(ch):ch for r in rows for ch in r["channels"]}.values())
            require(sum(bool(o.get("mcp_carrier")) for o in s.objects)-len(deleted) <= 64 and len(channels)+sum(len(r["couplings"])+len(r["handovers"]) for r in rows) <= 256,
                    "Animation budget exceeded.", "BUDGET_EXCEEDED")
            require(all(s.frame_start <= k["frame"] <= s.frame_end for ch in channels for k in ch["keys"]),
                    "Keys outside timeline.", "TIMELINE_CONFLICT")
            budgets.check()
            if not dry:
                j.commit()
                committed = True
    except Exception as error:
        exc = error if isinstance(error, BridgeError) else BridgeError("VALIDATION_ERROR", "Animation edit failed.")
        exc.details = {**(exc.details or {}), "operation_index": i}
        if exc is error:
            raise
        raise exc from error
    finally:
        if committed:
            s.frame_set(s.frame_start)
        else:
            s.frame_set(original[0],subframe=original[1])
        s.camera = camera
    return dict(validate_only=dry, handovers=reports, previous_channels=previous, animation_revision=inventory(s, cancellable=False)[1])

def gaps(pairs):
    from .measure import measure
    for start in range(0, len(pairs), 16):
        budgets.check()
        batch = pairs[start:start+16]
        queries = [dict(id="pair"+str(i), type="intersects", a=p["a"], b=p["b"], tolerance=1e-7)
                   for i, p in enumerate(batch)]
        report = measure(dict(queries=queries))
        for p, r in zip(batch, report["results"]):
            if not r["ok"]:
                raise BridgeError(**r["error"])
            hit = r["result"]
            gap = (hit["gap"] or 0.) * report["unit_scale"]
            overlap = hit["volume_overlap"] == "yes"
            yield dict(a=p["a"], b=p["b"], overlap=overlap, min_gap_m=gap,
                       relation=hit["relation"], volume_overlap=hit["volume_overlap"],
                       clear=hit["volume_overlap"] == "no" and gap >= p.get("min_gap_m", 0))


def evaluate_animation(args, context):
    import bpy
    s = bpy.context.scene
    check_revision(s, args)
    objects = [find(s, n, mutate=False) for n in args["objects"]]
    frames, previous, jumps = [], {}, {}
    with restore_time(s):
        for f in args["frames"]:
            budgets.check()
            require(s.frame_start <= f <= s.frame_end, "Frame outside timeline.", "TIMELINE_CONFLICT")
            s.frame_set(f)
            graph = bpy.context.evaluated_depsgraph_get()
            poses = {}
            for obj in objects:
                o = obj.evaluated_get(graph)
                poses[obj.name] = dict(**pose(o), values=staging.values(obj))
                if args.get("continuity"):
                    pos = o.matrix_world.translation.copy()
                    jumps[obj.name] = max(jumps.get(obj.name, 0), (pos-previous.get(obj.name, pos)).length)
                    previous[obj.name] = pos
            frames.append(dict(frame=f, seconds=(f-s.frame_start)*s.render.fps_base/s.render.fps,
                               objects=poses, pairs=list(gaps(args.get("pairs", [])))))
            budgets.check()
    return dict(frames=frames, largest_jump_m=jumps, rest_frame_restored=timeline(s)["at_rest_frame"])
