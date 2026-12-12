"""Bounded Workbench scenes for modeling previews."""
from contextlib import contextmanager
import math

from ..protocol import BridgeError

DIRECTIONS = {
    "front": (0, -1, 0), "back": (0, 1, 0), "left": (-1, 0, 0),
    "right": (1, 0, 0), "top": (0, 0, 1), "iso": (4, -10, 4),
}
MATCAP = "clay_brown.exr"


MAX_OBJECTS = 128
# (corners, edges, vertices) summed over all drawn meshes. Measured with Workbench in background mode:
# 1M quads render in about 1 s, the wireframe modifier needs about 12 s at the same size, so wire modes get less.
MESH_BUDGET_SOLID = (8_388_608, 6_291_456, 2_097_152)
MESH_BUDGET_WIRE = (1_048_576, 1_572_864, 524_288)


def _sources(bpy, names, mode, evaluate=True, info=None):
    layer = bpy.context.view_layer
    if names is not None:
        objects = [layer.objects.get(name) for name in names]
        if any(obj is None or obj.type != "MESH" or not obj.visible_get(view_layer=layer) for obj in objects):
            raise BridgeError("VALIDATION_ERROR", "Focus objects must be visible meshes in the active view layer.")
    else:
        objects = []
        for obj in layer.objects:
            if obj.type == "MESH" and obj.visible_get(view_layer=layer):
                objects.append(obj)
                if len(objects) > MAX_OBJECTS:
                    break
    if not objects or len(objects) > MAX_OBJECTS:
        raise BridgeError("VALIDATION_ERROR", f"Select one to {MAX_OBJECTS} visible meshes for the modeling view.")
    if any(obj.mode != "OBJECT" for obj in objects):
        raise BridgeError("VALIDATION_ERROR", "Use object mode for previews.")
    modified = [obj for obj in objects if obj.data.shape_keys or any(m.show_viewport for m in obj.modifiers)]
    if info is not None:
        info["evaluation_mode"] = "viewport" if evaluate else "base_mesh"
        if modified and not evaluate:
            info["warnings"] = ["MODIFIERS_SKIPPED"]
    if evaluate and modified:
        if info is not None:
            info.update(evaluated=[obj.name for obj in modified],
                        modifier_count=sum(m.show_viewport for obj in modified for m in obj.modifiers))
        graph = bpy.context.evaluated_depsgraph_get()
        try:
            objects = [obj.evaluated_get(graph) for obj in objects]
            if any(obj.type != "MESH" or obj.data is None for obj in objects):
                raise ValueError("Missing evaluated mesh")
        except (RuntimeError, ValueError, ReferenceError) as error:
            raise BridgeError("EVALUATION_UNAVAILABLE", "Try scene mode or restrict focus_names.") from error
    elif any(obj.data.shape_keys for obj in objects):
        raise BridgeError("VALIDATION_ERROR", "Enable evaluation for shape keys.")
    corners, edges, vertices = MESH_BUDGET_SOLID if mode in {"solid", "matcap"} else MESH_BUDGET_WIRE
    if (sum(len(obj.data.loops) for obj in objects) > corners
        or sum(len(obj.data.edges) for obj in objects) > edges
        or sum(len(obj.data.vertices) for obj in objects) > vertices):
        raise BridgeError("VALIDATION_ERROR", "Modeling view exceeds the mesh budget. Narrow focus_names or use scene mode.")
    return objects


@contextmanager
def modeling_scene(bpy, mode, view, names, samples, evaluate=True, info=None, options=None):
    from mathutils import Vector

    sources = _sources(bpy, names, mode, evaluate, info)
    options = options or {}
    framed = set(options.get("frame_names", ()))
    selected = [source for source in sources if not framed or source.name in framed]
    if framed and len(selected) != len(framed):
        raise BridgeError("VALIDATION_ERROR", "Frame objects must be visible meshes.")
    corners = [obj.matrix_world @ Vector(corner) for obj in selected for corner in obj.bound_box]
    matcap = {"clay": MATCAP, "stripes_h": "check_reflection_horizontal.exr",
              "stripes_v": "check_reflection_vertical.exr", "normals": "check_normal+y.exr"}[options.get("matcap", "clay")]
    if not all(math.isfinite(value) and abs(value) <= 1_000_000 for corner in corners for value in corner):
        raise BridgeError("VALIDATION_ERROR", "Modeling view requires bounded finite coordinates.")
    lo = Vector(tuple(min(corner[i] for corner in corners) for i in range(3)))
    hi = Vector(tuple(max(corner[i] for corner in corners) for i in range(3)))
    center = (lo + hi) / 2
    diameter = max((hi - lo).length, 0.1)
    if mode == "matcap" and not any(light.name == matcap and light.type == "MATCAP"
                                     for light in bpy.context.preferences.studio_lights):
        raise BridgeError("RENDER_FAILED", f"Preview Matcap {matcap} is unavailable.", status=500)

    scene = bpy.data.scenes.new("Bridge Modeling Preview")
    owned = []

    def own(collection, datablock):
        owned.append((collection, datablock))
        return datablock

    try:
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.render_aa = "OFF" if samples == 1 else "FXAA" if samples < 8 else "8" if samples < 16 else "16"
        scene.world = own(bpy.data.worlds, bpy.data.worlds.new("Bridge Preview World"))
        scene.world.color = (0.12, 0.13, 0.16)
        scene.view_settings.view_transform = "Standard"
        shading = scene.display.shading
        shading.color_type = "OBJECT"
        shading.background_type = "WORLD"
        shading.light = "MATCAP" if mode == "matcap" else "STUDIO"
        shading.show_shadows = False
        shading.show_cavity = options.get("cavity", False)
        shading.show_object_outline = False
        if mode == "matcap":
            shading.studio_light = matcap

        for source in sources:
            mesh = own(bpy.data.meshes, bpy.data.meshes.new_from_object(source) if source.is_evaluated else source.data.copy())
            mesh.name = "Bridge Preview Mesh"
            body = own(bpy.data.objects, bpy.data.objects.new("Bridge Preview Body", mesh))
            scene.collection.objects.link(body)
            if "section" in options:
                from .preview_section import cut
                cut(mesh, source.matrix_world, options["section"], info, bpy, scene, own)
            else:
                body.matrix_world = source.matrix_world.copy()
            body.color = (0.38, 0.67, 0.92, 1)
            if mode in {"wireframe", "solid_wire"}:
                wire = body
                if mode == "solid_wire":
                    wire = own(bpy.data.objects, bpy.data.objects.new("Bridge Preview Wire", mesh))
                    scene.collection.objects.link(wire)
                    wire.matrix_world = body.matrix_world.copy()
                    wire.color = (0.025, 0.035, 0.05, 1)
                modifier = wire.modifiers.new("Bridge Preview Wire", "WIREFRAME")
                modifier.thickness = max(min(diameter * 0.005, 0.1), 0.0001)
                modifier.offset = 1.0
                modifier.use_boundary = True
                modifier.use_replace = True

        data = own(bpy.data.cameras, bpy.data.cameras.new("Bridge Preview Camera"))
        data.type = "ORTHO"
        data.ortho_scale = diameter * 1.15
        data.clip_end = max(100.0, diameter * 8)
        camera = own(bpy.data.objects, bpy.data.objects.new("Bridge Preview Camera", data))
        scene.collection.objects.link(camera)
        if view == "custom":
            az, el = (math.radians(options[k]) for k in ("azimuth_deg", "elevation_deg"))
            direction = Vector((math.sin(az)*math.cos(el), -math.cos(az)*math.cos(el), math.sin(el)))
        else:
            direction = Vector(DIRECTIONS[view]).normalized()
        if framed or view == "custom" or options.get("_sheet_cell"):
            data.ortho_scale *= max(options["width"],options["height"]) / min(options["width"],options["height"])
        camera.location = center + direction * diameter * 2
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        scene.camera = camera
        yield scene, camera
    finally:
        bpy.data.scenes.remove(scene)
        for collection, datablock in reversed(owned):
            collection.remove(datablock)
