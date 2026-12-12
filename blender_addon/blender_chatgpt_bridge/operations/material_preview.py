"""Material preview scenes own all modified datablocks and clean them on exit."""
from contextlib import contextmanager

from ..graph_codec import graph_revision
from ..preview_geometry import LIGHTS, geometry, layout
from ..protocol import BridgeError
from .graph_editing import BlenderGraph
from .graph_edit_ops import fail


def environment(bpy, world, args):
    darkness = args.get("lighting") == "dark_room_emissive" or args.get("background") == "dark"
    low, high = (0.008, 0.045) if darkness else (0.11, 0.28)
    # Blender translates default node names when creating the preview world.
    background = next((node for node in world.node_tree.nodes
                       if node.bl_idname == "ShaderNodeBackground"), None)
    if background is None:
        fail("VALIDATION_ERROR", "Preview world has no background shader.")
    graph = BlenderGraph(bpy, world, "world", world.node_tree.name)
    before = graph_revision(graph.snapshot())
    ops = [
        {"op":"add_node","node":"Preview Coordinates","type":"ShaderNodeTexCoord"},
        {"op":"add_node","node":"Preview Components","type":"ShaderNodeSeparateXYZ"},
        {"op":"add_node","node":"Preview Gradient","type":"ShaderNodeValToRGB"},
        {"op":"set_ramp","node":"Preview Gradient","ramp_elements":[
            {"position":0,"color":[low,low,low,1]}, {"position":1,"color":[high,high,high,1]}]},
        {"op":"link","from_node":"Preview Coordinates","from_socket":"Window","to_node":"Preview Components","to_socket":"Vector"},
        {"op":"link","from_node":"Preview Components","from_socket":"Y","to_node":"Preview Gradient","to_socket":"Fac"},
        {"op":"link","from_node":"Preview Gradient","from_socket":"Color","to_node":background.name,"to_socket":"Color"},
    ]
    graph.patch({"ops": ops}, before)


def guarded_tree(tree, seen):
    if tree is None or tree in seen:
        return
    seen.add(tree)
    if len(seen) > 64:
        fail("BUDGET_EXCEEDED", "Material preview exceeds the shader group budget.")
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeScript":
            fail("VALIDATION_ERROR", "Script shader nodes are unavailable in material preview.")
        if node.bl_idname == "ShaderNodeGroup":
            guarded_tree(node.node_tree, seen)


def checker(material, *, overlay):
    tree = material.node_tree
    output = next((node for node in tree.nodes if node.bl_idname == "ShaderNodeOutputMaterial" and node.is_active_output), None)
    if output is None:
        fail("VALIDATION_ERROR", "Calibration material requires an active output.")
    coords = tree.nodes.new("ShaderNodeTexCoord")
    pattern = tree.nodes.new("ShaderNodeTexChecker")
    pattern.inputs["Scale"].default_value = 10 if overlay else 16
    pattern.inputs["Color1"].default_value = (0.78, 0.78, 0.78, 1)
    pattern.inputs["Color2"].default_value = (0.12, 0.12, 0.12, 1)
    tree.links.new(coords.outputs["UV"], pattern.inputs["Vector"])
    if overlay and output.inputs["Surface"].is_linked:
        original = output.inputs["Surface"].links[0].from_socket
        mix = tree.nodes.new("ShaderNodeMixShader")
        mix.inputs[0].default_value = 0.45
        tree.links.new(original, mix.inputs[1])
        tree.links.new(pattern.outputs["Color"], mix.inputs[2])
        tree.links.new(mix.outputs[0], output.inputs["Surface"])
    else:
        shader = tree.nodes.new("ShaderNodeEmission")
        shader.inputs["Strength"].default_value = 0.65
        tree.links.new(pattern.outputs["Color"], shader.inputs["Color"])
        tree.links.new(shader.outputs[0], output.inputs["Surface"])


@contextmanager
def material_scene(bpy, args):
    from mathutils import Vector

    names = args["material_names"]
    sources = [bpy.data.materials.get(name) for name in names]
    if any(source is None for source in sources):
        fail("MATERIAL_NOT_FOUND", "An exact preview material does not exist.")
    for source in sources:
        guarded_tree(source.node_tree, set())
    columns, rows, dx, dz, span = layout(len(names), args["width"], args["height"])
    scene = bpy.data.scenes.new("Bridge Material Preview")
    owned = []

    def own(collection, datablock):
        owned.append((collection, datablock))
        return datablock

    def link(name, data):
        body = own(bpy.data.objects, bpy.data.objects.new(name, data))
        scene.collection.objects.link(body)
        return body

    try:
        scene.render.engine = "BLENDER_EEVEE" if args.get("engine", "cycles") == "eevee" else "CYCLES"
        scene.render.threads_mode = "FIXED"
        scene.render.threads = 4
        if scene.render.engine == "CYCLES":
            scene.cycles.device = "CPU"
        else:
            scene.eevee.taa_render_samples = args["samples"]
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.exposure = args.get("exposure_ev", 0)
        scene.world = own(bpy.data.worlds, bpy.data.worlds.new("Bridge Material World"))
        environment(bpy, scene.world, args)
        if args.get("background") == "checker":
            material = own(bpy.data.materials, bpy.data.materials.new("Bridge Preview Background"))
            checker(material, overlay=False)
            mesh = own(bpy.data.meshes, bpy.data.meshes.new("Bridge Preview Background"))
            geometry(mesh, "plane")
            mesh.materials.append(material)
            back = link("Bridge Preview Background", mesh)
            back.location.y = 2.4
            back.scale = (1.1 * columns * dx / 1.74, 1, 1.1 * rows * dz / 1.74)
        for index, source in enumerate(sources):
            if args.get("uv_test"):
                material = own(bpy.data.materials, source.copy())
                checker(material, overlay=True)
            else:
                material = source
            mesh = own(bpy.data.meshes, bpy.data.meshes.new("Bridge Calibration Mesh"))
            geometry(mesh, args.get("geometry", "sphere"))
            mesh.materials.append(material)
            body = link("Bridge Calibration Body", mesh)
            row, col = divmod(index, columns)
            body.location = ((col - (columns - 1) / 2) * dx, 0, ((rows - 1) / 2 - row) * dz)
        for location, power, size in LIGHTS[args.get("lighting", "studio_neutral")]:
            lamp = own(bpy.data.lights, bpy.data.lights.new("Bridge Calibration Light", "AREA"))
            lamp.energy = power * max(columns, rows)
            lamp.shape = "DISK"
            lamp.size = size * max(columns, rows) ** 0.5
            obj = link("Bridge Calibration Light", lamp)
            obj.location = Vector(location) * max(columns, rows) ** 0.5
            obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
        data = own(bpy.data.cameras, bpy.data.cameras.new("Bridge Calibration Camera"))
        data.type = "ORTHO"
        data.ortho_scale = span
        camera = link("Bridge Calibration Camera", data)
        camera.location = (0, -12, 0)
        camera.rotation_euler = Vector((0, 1, 0)).to_track_quat("-Z", "Y").to_euler()
        yield scene, camera
    except BaseException as original:
        try:
            cleanup_scene(bpy.data.scenes, scene, owned)
        except BridgeError as cleanup:
            original.add_note(cleanup.message)
            if isinstance(original, BridgeError):
                original.details = {**(original.details or {}), **(cleanup.details or {})}
        raise
    else:
        cleanup_scene(bpy.data.scenes, scene, owned)


def cleanup_scene(scenes, scene, owned):
    errors = []
    for collection, datablock in [(scenes, scene), *reversed(owned)]:
        try:
            collection.remove(datablock)
        except Exception as error:
            errors.append(error)
    if errors:
        fail("RENDER_FAILED", "Temporary material preview cleanup did not complete.",
             cleanup_failures=len(errors))


def statistics(bpy, path, args):
    import numpy as np

    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size[:]
        values = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(values)
        values = values.reshape(height, width, 4)
        names = args["material_names"]
        columns, rows, _, _, _ = layout(len(names), width, height)
        result = []
        for index, name in enumerate(names):
            row, col = divmod(index, columns)
            cell = values[(rows - row - 1) * height // rows:(rows - row) * height // rows,
                          col * width // columns:(col + 1) * width // columns, :3]
            luminance = cell @ np.array([0.2126, 0.7152, 0.0722])
            result.append({"material_name": name, "mean_rgb": cell.mean(axis=(0, 1)).tolist(),
                           "mean_luminance": float(luminance.mean()),
                           "dark_clip_fraction": float(np.mean(luminance <= 0.01)),
                           "light_clip_fraction": float(np.mean(luminance >= 0.99))})
        return {"basis": "decoded_preview_cells", "materials": result}
    finally:
        bpy.data.images.remove(image)
