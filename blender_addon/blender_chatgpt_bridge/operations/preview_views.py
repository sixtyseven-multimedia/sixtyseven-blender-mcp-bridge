"""Bounded Workbench scenes for modeling previews."""
from contextlib import contextmanager
import math

from ..protocol import BridgeError

DIRECTIONS = {
    "front": (0, -1, 0), "back": (0, 1, 0), "left": (-1, 0, 0),
    "right": (1, 0, 0), "top": (0, 0, 1), "iso": (4, -10, 4),
}
MATCAP = "clay_brown.exr"


def _sources(bpy, names):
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
                if len(objects) > 32:
                    break
    if not objects or len(objects) > 32:
        raise BridgeError("VALIDATION_ERROR", "Select one to 32 visible meshes for the modeling view.")
    for obj in objects:
        if obj.mode != "OBJECT" or obj.data.shape_keys or any(mod.show_viewport for mod in obj.modifiers):
            raise BridgeError("VALIDATION_ERROR", "Modeling views require base meshes without active modifiers.")
    if (sum(len(obj.data.loops) for obj in objects) > 32_768
        or sum(len(obj.data.edges) for obj in objects) > 8192
        or sum(len(obj.data.vertices) for obj in objects) > 8192):
        raise BridgeError("VALIDATION_ERROR", "Modeling view exceeds the mesh budget.")
    return objects


@contextmanager
def modeling_scene(bpy, mode, view, names, samples):
    from mathutils import Vector

    sources = _sources(bpy, names)
    corners = [obj.matrix_world @ Vector(corner) for obj in sources for corner in obj.bound_box]
    if not all(math.isfinite(value) and abs(value) <= 1_000_000 for corner in corners for value in corner):
        raise BridgeError("VALIDATION_ERROR", "Modeling view requires bounded finite coordinates.")
    lo = Vector(tuple(min(corner[i] for corner in corners) for i in range(3)))
    hi = Vector(tuple(max(corner[i] for corner in corners) for i in range(3)))
    center = (lo + hi) / 2
    diameter = max((hi - lo).length, 0.1)
    if mode == "matcap" and not any(light.name == MATCAP and light.type == "MATCAP"
                                     for light in bpy.context.preferences.studio_lights):
        raise BridgeError("RENDER_FAILED", "The fixed preview Matcap is unavailable.", status=500)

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
        shading.show_cavity = False
        shading.show_object_outline = False
        if mode == "matcap":
            shading.studio_light = MATCAP

        for source in sources:
            vertices = [tuple(vertex.co) for vertex in source.data.vertices]
            edges = [tuple(edge.vertices) for edge in source.data.edges]
            faces = [tuple(face.vertices) for face in source.data.polygons]
            mesh = own(bpy.data.meshes, bpy.data.meshes.new("Bridge Preview Mesh"))
            mesh.from_pydata(vertices, edges, faces)
            mesh.update()
            body = own(bpy.data.objects, bpy.data.objects.new("Bridge Preview Body", mesh))
            scene.collection.objects.link(body)
            body.matrix_world = source.matrix_world.copy()
            body.color = (0.38, 0.67, 0.92, 1)
            if mode in {"wireframe", "solid_wire"}:
                wire = body
                if mode == "solid_wire":
                    wire = own(bpy.data.objects, bpy.data.objects.new("Bridge Preview Wire", mesh))
                    scene.collection.objects.link(wire)
                    wire.matrix_world = source.matrix_world.copy()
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
        direction = Vector(DIRECTIONS[view]).normalized()
        camera.location = center + direction * diameter * 2
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        scene.camera = camera
        yield scene, camera
    finally:
        bpy.data.scenes.remove(scene)
        for collection, datablock in reversed(owned):
            collection.remove(datablock)
