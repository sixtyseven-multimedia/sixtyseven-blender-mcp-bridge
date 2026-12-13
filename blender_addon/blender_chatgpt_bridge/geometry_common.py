"""Shared resource preflight and evaluated mesh acquisition."""

from .operations import mesh
from .protocol import BridgeError
from .revision import MODIFIER_TYPES, evaluation_revision

# Estimated number of output elements for a permitted modifier stack.
EVALUATION_GROWTH = 4_194_304


def preflight_evaluation(obj, pending=None):
    # Bound growth before asking Blender to evaluate any admitted modifier.
    mesh._bounds(obj.data)
    from .operations.animation_visibility import managed
    if obj.data.shape_keys or len(obj.constraints) or (obj.animation_data and not managed(obj)):
        mesh._fail("Animated/constrained/shape-key evaluation unsupported. Animate an Empty carrier instead.")
    active = [modifier for modifier in obj.modifiers if modifier.show_viewport]
    if pending is not None:
        active.append(pending)
    if any(mod.type not in MODIFIER_TYPES or (mod.type == "SOLIDIFY" and mod.solidify_mode != "EXTRUDE")
           for mod in active):
        # Keep the historical error for inputs already refused by the previous evaluator.
        mesh._fail("Only base meshes or one simple Solidify modifier supported.")
    if len(active) > 4:
        raise BridgeError("GEOMETRY_REJECTED", "Modifier stack is outside the evaluation allowlist.", status=409)
    base = obj.data
    if len(active) == 1 and active[0].type == "SOLIDIFY" and active[0].solidify_mode == "EXTRUDE":
        if len(base.vertices) > 1_200_000 or len(base.edges) > 3_600_000 or len(base.polygons) > 1_200_000:
            mesh._fail("Solidify input exceeds budget.")
        return

    growth = max(len(base.vertices), len(base.edges), len(base.loops), 1)
    for modifier in active:
        if modifier.type == "MIRROR":
            growth *= 2 ** sum(modifier.use_axis)
        elif modifier.type == "SUBSURF":
            # Limit-surface evaluation is superlinear around high-valence poles (a UV sphere with 64k corners took about 6 s,
            # one with 400k corners about 150 s, measured), so it keeps a much smaller budget than plain subdivision.
            if modifier.levels > 6 or modifier.use_limit_surface and len(base.loops) > 32_768:
                raise BridgeError("BUDGET_EXCEEDED", "Subdivision exceeds evaluation budget.", status=409)
            growth *= 4 ** modifier.levels
        elif modifier.type == "SOLIDIFY":
            growth *= 8
        elif modifier.type == "BEVEL":
            growth *= 8 * (modifier.segments + 1) ** 2
        elif modifier.type == "ARRAY":
            if (modifier.fit_type != "FIXED_COUNT" or modifier.count > 128 or modifier.use_object_offset
                    or modifier.start_cap or modifier.end_cap):
                raise BridgeError("GEOMETRY_REJECTED", "Array evaluation requires a fixed count and numeric offsets.", status=409)
            growth *= modifier.count
        elif modifier.type == "TRIANGULATE":
            growth *= 3
        elif modifier.type == "WELD" and modifier.vertex_group:
            raise BridgeError("GEOMETRY_REJECTED", "Evaluation of group-bound Weld is unavailable.", status=409)
        if growth > EVALUATION_GROWTH:
            raise BridgeError("BUDGET_EXCEEDED", "Estimated modifier growth exceeds evaluation budget.", status=409)


def evaluated_mesh(obj, check_time=None):
    """Return the evaluated object, temporary mesh and revisions.

    The caller must release the temporary mesh with `to_mesh_clear()`.
    """
    preflight_evaluation(obj)
    bpy = mesh._bpy()
    bpy.context.view_layer.update()
    if check_time is not None:
        check_time()
    own, revision = evaluation_revision(obj, bpy.context.scene)
    if check_time is not None:
        check_time()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if check_time is not None:
        check_time()
    data = evaluated.to_mesh()
    if data is None:
        mesh._fail("Evaluation yielded no mesh.")
    return evaluated, data, own, revision
