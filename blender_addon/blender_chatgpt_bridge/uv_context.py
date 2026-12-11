"""Run UV operators against a disposable copy before publishing loop results."""
from contextlib import contextmanager
import math

from .operations.graph_edit_ops import fail


@contextmanager
def uv_context(bpy, obj, layer_name, faces, *, use_seams):
    if bpy.context.mode != "OBJECT":
        fail("BLENDER_CONTEXT_ERROR", "UV operators require Object Mode before starting.")
    scene = copy = clone = None
    try:
        scene = bpy.data.scenes.new("Bridge UV workspace")
        clone = obj.data.copy()
        copy = bpy.data.objects.new("Bridge UV work mesh", clone)
        scene.collection.objects.link(copy)
        view = scene.view_layers[0]
        view.objects.active = copy
        copy.select_set(True, view_layer=view)
        scene.tool_settings.use_uv_select_sync = True
        scene.tool_settings.mesh_select_mode = (False, False, True)
        layer = clone.uv_layers[layer_name]
        layer.active = True
        for edge in clone.edges:
            edge.hide = False
            edge.select = False
            if not use_seams:
                edge.use_seam = False
        for vert in clone.vertices:
            vert.hide = False
            vert.select = False
        selected = set(faces)
        for face in clone.polygons:
            face.hide = False
            face.select = face.index in selected
        with bpy.context.temp_override(scene=scene, view_layer=view, object=copy, active_object=copy,
                                       selected_objects=[copy], selected_editable_objects=[copy]):
            if bpy.ops.object.mode_set(mode="EDIT") != {"FINISHED"}:
                fail("BLENDER_CONTEXT_ERROR", "Could not enter the disposable UV edit context.")
            try:
                import bmesh

                edit_mesh = bmesh.from_edit_mesh(clone)
                for face in edit_mesh.faces:
                    face.select_set(face.index in selected)
                edit_mesh.select_flush_mode()
                bmesh.update_edit_mesh(clone, loop_triangles=False, destructive=False)
                with bpy.context.temp_override(edit_object=copy):
                    yield clone
            finally:
                if copy.mode == "EDIT":
                    bpy.ops.object.mode_set(mode="OBJECT")
    finally:
        if copy is not None:
            bpy.data.objects.remove(copy, do_unlink=True)
        if clone is not None:
            bpy.data.meshes.remove(clone)
        if scene is not None:
            bpy.data.scenes.remove(scene)


def write_operator(bpy, obj, layer, faces, args, geometry):
    action = args["action"]
    with uv_context(bpy, obj, layer.name, faces, use_seams=args.get("use_seams", True)) as clone:
        if action == "pack_islands":
            result = bpy.ops.uv.pack_islands(rotate=args.get("rotate", True), margin=args.get("margin", 0.02))
        elif args.get("method") == "smart_project":
            result = bpy.ops.uv.smart_project(angle_limit=math.radians(args.get("angle_limit", 66)),
                                              island_margin=args.get("margin", 0.02))
        else:
            result = bpy.ops.uv.unwrap(method=args.get("method", "angle_based").upper(),
                                      margin=args.get("margin", 0.02))
        if result != {"FINISHED"}:
            fail("BLENDER_CONTEXT_ERROR", "Blender did not complete the UV operator.")
        if bpy.ops.object.mode_set(mode="OBJECT") != {"FINISHED"}:
            fail("BLENDER_CONTEXT_ERROR", "Could not flush UV edit data.")
        updated = geometry.read_uv(clone.uv_layers[layer.name], len(clone.loops))
    values = geometry.read_uv(layer, len(obj.data.loops))
    for index in faces:
        loops = list(geometry.loops_for(obj.data.polygons[index]))
        values[loops] = updated[loops]
    geometry.write_uv(layer, values)
