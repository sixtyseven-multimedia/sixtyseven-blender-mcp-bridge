"""Convert procedural surface colors to per-object textures in the worker copy."""
import time

import bpy


def channels(material):
    tree = getattr(material, "node_tree", None)
    if not tree:
        return
    output = tree.get_output_node("CYCLES")
    if not output or not output.inputs["Surface"].links:
        return
    shader = output.inputs["Surface"].links[0].from_node
    if shader.type == "BSDF_PRINCIPLED":
        inputs = ("Base Color", "Emission Color")
    elif shader.type in {"EMISSION","BSDF_DIFFUSE"}:
        inputs = ("Color",)
    else:
        return
    for name in inputs:
        socket = shader.inputs[name]
        if not socket.links:
            continue
        node = socket.links[0].from_node
        if node.type == "TEX_IMAGE":
            vector = node.inputs["Vector"]
            if not vector.links or vector.links[0].from_node.type == "UVMAP":
                continue
        yield name


def dependencies(socket, seen):
    for link in socket.links:
        node = link.from_node
        if node not in seen:
            seen.add(node)
            for source in node.inputs:
                dependencies(source,seen)


def recovered_nodes(mat,keys):
    tree = mat.node_tree
    shader = tree.get_output_node("CYCLES").inputs["Surface"].links[0].from_node
    baked, remaining = set(),set()
    for socket in shader.inputs:
        dependencies(socket,baked if socket.name in keys else remaining)
    return {f"Shader approximation: {mat.name} / {node.name}" for node in baked-remaining}


def facing_from_camera(tree, scene, report, name):
    """EMIT rays follow the normal. Freeze Layer Weight facing from the export camera."""
    for layer in list(tree.nodes):
        if layer.type != "LAYER_WEIGHT" or not layer.outputs["Facing"].links:
            continue
        if not scene.camera:
            report["simplifications"].append("No camera for facing: "+name)
            continue
        def vector(operation, a, b):
            n = tree.nodes.new("ShaderNodeVectorMath")
            n.operation = operation
            for i, value in enumerate((a,b)):
                if isinstance(value, bpy.types.NodeSocket):
                    tree.links.new(value,n.inputs[i])
                elif value is not None:
                    n.inputs[i].default_value = value
            return n.outputs["Value" if operation=="DOT_PRODUCT" else "Vector"]

        def scalar(operation, a, b):
            n = tree.nodes.new("ShaderNodeMath")
            n.operation = operation
            for i, value in enumerate((a,b)):
                if isinstance(value, bpy.types.NodeSocket):
                    tree.links.new(value,n.inputs[i])
                else:
                    n.inputs[i].default_value = value
            return n.outputs[0]

        geometry = tree.nodes.new("ShaderNodeNewGeometry")
        camera = scene.camera
        if camera.data.type == "ORTHO":
            direction = camera.matrix_world.col[2].xyz.normalized()
        else:
            delta = vector("SUBTRACT",camera.matrix_world.translation,geometry.outputs["Position"])
            direction = vector("NORMALIZE",delta,None)
        normal = layer.inputs["Normal"]
        normal = normal.links[0].from_socket if normal.links else geometry.outputs["Normal"]
        dot = scalar("ABSOLUTE",vector("DOT_PRODUCT",normal,direction),0)
        blend = min(.99999,max(.00001,layer.inputs["Blend"].default_value))
        exponent = 2*blend if blend<=.5 else .5/(1-blend)
        value = scalar("SUBTRACT",1.,scalar("POWER",dot,exponent))
        for link in list(layer.outputs["Facing"].links):
            tree.links.new(value,link.to_socket)
        report["simplifications"].append("Facing fixed to camera "+camera.name+" for "+name)


def unwrap(obj, size):
    # A separate atlas also handles overlapping, tiled and mirrored source UVs.
    # Preserve the render UV used by existing texture-coordinate nodes.
    mesh = obj.data
    original = next((uv.name for uv in mesh.uv_layers if uv.active_render),None)
    uv = mesh.uv_layers.new(name="ExportBake",do_init=False)
    mesh.uv_layers.active = uv
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=2/size,margin_method="FRACTION")
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    if original:
        mesh.uv_layers[original].active_render = True
    return mesh.uv_layers.active.name


def bake_socket(obj, mat, key, uv, size):
    tree = mat.node_tree
    output = tree.get_output_node("CYCLES")
    surface = output.inputs["Surface"]
    original = surface.links[0].from_socket
    socket = original.node.inputs[key]
    src = socket.links[0].from_socket
    image = bpy.data.images.new(mat.name+" "+key,width=size,height=size,alpha=False)
    if key=="Roughness":
        image.colorspace_settings.name = "Non-Color"
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    tree.nodes.active = texture
    emission = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(src,emission.inputs["Color"])
    tree.links.new(emission.outputs[0],surface)
    try:
        result = bpy.ops.object.bake(type="EMIT",target="IMAGE_TEXTURES",uv_layer=uv,
                                    use_clear=True,use_selected_to_active=False,
                                    margin=max(2,size//256),margin_type="EXTEND")
        if "FINISHED" not in result:
            raise RuntimeError("Bake canceled")
    finally:
        tree.nodes.remove(emission)
        tree.links.new(original,surface)
    uv_node = tree.nodes.new("ShaderNodeUVMap")
    uv_node.uv_map = uv
    tree.links.new(uv_node.outputs[0],texture.inputs["Vector"])
    tree.links.new(texture.outputs["Color"],socket)
    if key=="Color":
        # glTF understands the Principled equivalents of standalone diffuse
        # and emission closures, including their color texture connections.
        shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
        if original.node.type=="EMISSION":
            shader.inputs["Base Color"].default_value = (0,0,0,1)
            shader.inputs["Specular IOR Level"].default_value = 0
            strength = original.node.inputs["Strength"]
            shader.inputs["Emission Strength"].default_value = strength.default_value
            if strength.links:
                tree.links.new(strength.links[0].from_socket,shader.inputs["Emission Strength"])
            tree.links.new(texture.outputs["Color"],shader.inputs["Emission Color"])
        else:
            shader.inputs["Roughness"].default_value = original.node.inputs["Roughness"].default_value
            tree.links.new(texture.outputs["Color"],shader.inputs["Base Color"])
        tree.links.new(shader.outputs[0],surface)
    texture.select = False
    tree.nodes.active = None


def prepare_meshes(objects, report, update):
    """Snapshot final faces and material indices before assigning bake UVs.

    Baking the base cage would make every generated copy share the same atlas
    islands. Capture the evaluated mesh only when a material needs baking.
    """
    graph = bpy.context.evaluated_depsgraph_get()
    pending = []
    skipped = set()
    for obj in objects:
        if obj.type!="MESH" or obj.hide_render:
            continue
        modifiers = [m for m in obj.modifiers if m.show_render]
        if not any(m.type!="ARMATURE" for m in modifiers):
            continue
        evaluated = obj.evaluated_get(graph)
        # Dependency-graph IDs are temporary and must never be assigned to Main.
        materials = [slot.material.original if slot.material else None
                     for slot in evaluated.material_slots]
        used = {face.material_index for face in evaluated.data.polygons}
        targets = [m for i,m in enumerate(materials) if i in used and m and any(channels(m))]
        if not targets:
            continue
        if obj.data.shape_keys or any(m.type=="ARMATURE" for m in modifiers):
            for mat in targets:
                report["simplifications"].append(
                    f"Cannot bake {obj.name} / {mat.name}: live deformation with geometry modifiers")
            skipped.add(obj)
            continue
        update(stage="evaluating",bake_object=obj.name)
        mesh = bpy.data.meshes.new_from_object(evaluated,preserve_all_data_layers=True,depsgraph=graph)
        pending.append((obj,mesh,materials))
    # Do not invalidate the dependency graph until every mesh is captured.
    for obj,mesh,materials in pending:
        obj.modifiers.clear()
        obj.data = mesh
        for index,material in enumerate(materials):
            if index<len(mesh.materials):
                mesh.materials[index] = material
            else:
                mesh.materials.append(material)
        report.setdefault("evaluated_for_bake",[]).append(obj.name)
    if pending:
        bpy.context.view_layer.update()
    return skipped


def bake(scene, objects, job, report, update):
    start = time.monotonic()
    report["baked"] = []
    tasks = {}
    skipped = prepare_meshes(objects,report,update)
    for obj in objects:
        if obj.hide_render or obj in skipped:
            continue
        used = {face.material_index for face in obj.data.polygons} if obj.type=="MESH" else None
        for index, slot in enumerate(obj.material_slots):
            if used is not None and index not in used:
                continue
            keys = list(channels(slot.material))
            if not keys:
                continue
            if obj.type!="MESH" or obj.name not in bpy.context.view_layer.objects:
                report["simplifications"].append("Cannot bake "+obj.name+" / "+slot.material.name)
                continue
            # A procedural roughness map changes the color of reflected studio light.
            shader = slot.material.node_tree.get_output_node("CYCLES").inputs["Surface"].links[0].from_node
            if shader.type=="BSDF_PRINCIPLED":
                rough = shader.inputs["Roughness"]
                if rough.links and rough.links[0].from_node.type=="MATH":
                    keys.append("Roughness")
            tasks.setdefault(obj,[]).append((index,keys))
    total = sum(len(keys) for slots in tasks.values() for _,keys in slots)
    if not total:
        return
    # Cycles writes to the active image of every material slot. Prevent an
    # unrelated slot from receiving pixels destined for another material.
    for obj in tasks:
        for slot in obj.material_slots:
            if slot.material and slot.material.node_tree:
                slot.material.node_tree.nodes.active = None
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    active = bpy.context.view_layer.objects
    bpy.ops.object.select_all(action="DESELECT")
    limit = min(job.get("texture_max_size",4096),2048 if job["profile"]=="web" else 4096)
    for obj, slots in tasks.items():
        update(stage="baking",bake_object=obj.name,bake_total=total,bake_done=len(report["baked"]))
        obj.hide_viewport = obj.hide_select = False
        obj.hide_set(False)
        active.active = obj
        obj.select_set(True)
        if obj.data.users>1:
            obj.data = obj.data.copy()
        resolution = 1024 if max(obj.dimensions)>.8 else 512
        size = min(limit,resolution if job["profile"]=="web" else 2*resolution)
        uv = unwrap(obj,size)
        for index,keys in slots:
            slot = obj.material_slots[index]
            source = slot.material
            recovered = recovered_nodes(source,keys)
            report["simplifications"] = [note for note in report["simplifications"] if note not in recovered]
            mat = source.copy()
            slot.material = mat
            facing_from_camera(mat.node_tree,scene,report,obj.name)
            for key in keys:
                update(bake_channel=key)
                bake_socket(obj,mat,key,uv,size)
                channel = key
                if key=="Color":
                    root = source.node_tree.get_output_node("CYCLES").inputs["Surface"].links[0].from_node
                    channel = "Emission Color" if root.type=="EMISSION" else "Base Color"
                report["baked"].append(dict(object=obj.name,material=source.name,channel=channel,size=size))
                update(bake_done=len(report["baked"]))
        obj.select_set(False)
    report["bake_seconds"] = round(time.monotonic()-start,3)
    update(bake_seconds=report["bake_seconds"])
