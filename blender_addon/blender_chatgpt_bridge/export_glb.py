"""glTF scene export and independent import verification in the isolated worker."""
import json
import os
import struct

PARTS = {"MESH","CURVE","FONT","SURFACE","META"}


def has_tracks(data):
    ad = getattr(data,"animation_data",None)
    return bool(ad and (ad.action or ad.drivers or ad.nla_tracks))


def animated(scene):
    return any(has_tracks(o) or has_tracks(o.data) or has_tracks(getattr(o.data,"shape_keys",None)) or
               any(has_tracks(getattr(slot.material,"node_tree",None)) for slot in o.material_slots)
               for o in scene.objects)


def curves(obj):
    ad = getattr(obj,"animation_data",None)
    if ad and ad.action:
        for layer in ad.action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(ad.action_slot)
                if bag:
                    yield from bag.fcurves


def losses(scene,objects):
    import bpy
    graph = bpy.context.evaluated_depsgraph_get()
    notes = set()
    if scene.world:
        notes.add("World: "+scene.world.name)
        if scene.world.node_tree and any(n.type in {"VOLUME_PRINCIPLED","VOLUME_SCATTER","VOLUME_ABSORPTION"}
                                         for n in scene.world.node_tree.nodes):
            notes.add("Fog: "+scene.world.name)
    if getattr(scene,"compositing_node_group",None):
        notes.add("Compositor: "+scene.compositing_node_group.name)
    for o in objects:
        if o.type in {"GREASEPENCIL","GPENCIL","VOLUME","POINTCLOUD","CURVES"}:
            notes.add(f"Unsupported {o.type}: {o.name}")
        if o.type=="LIGHT" and o.data.type=="AREA":
            notes.add("Area light unsupported: "+o.name)
        if o.type in {"LIGHT","CAMERA"} and has_tracks(o.data):
            paths = [f.data_path for f in curves(o.data)]
            paths.extend(f.data_path for f in o.data.animation_data.drivers)
            for path in paths or ["light or camera data"]:
                notes.add(f"Animation: {o.name} {path}")
        # Include Set Material even when the user explicitly disables baking.
        owner = o.evaluated_get(graph) if any(m.type=="NODES" for m in o.modifiers) else o
        for slot in owner.material_slots:
            mat = slot.material
            if not mat or not mat.node_tree:
                continue
            if has_tracks(mat.node_tree):
                notes.add(f"Animation: {o.name} / {mat.name} shader or emission")
            for n in mat.node_tree.nodes:
                if n.type not in {"TEX_IMAGE","BSDF_PRINCIPLED","OUTPUT_MATERIAL","NORMAL_MAP",
                                  "TEX_COORD","MAPPING","UVMAP","SEPARATE_COLOR","REROUTE"}:
                    notes.add(f"Shader approximation: {mat.name} / {n.name}")
                if n.type.startswith("VOLUME"):
                    notes.add("Fog: "+o.name)
    return sorted(notes)


def visibility(scene,objects,frames,update):
    # H11 derives hide_render on each drawable descendant. Do not zero ancestors:
    # children must retain the evaluated transforms of their moving carriers.
    affected = [o for o in objects if o.type in PARTS and any(f.data_path=="hide_render" for f in curves(o))]
    for o in objects:
        if o.type=="EMPTY" and any(f.data_path=="hide_render" for f in curves(o)):
            for f in curves(o):
                if f.data_path in {"hide_render","hide_viewport"}:
                    f.mute = True
            o.hide_render = o.hide_viewport = False
    if not affected:
        return set()
    sampled = {o:[] for o in affected}
    for frame in frames:
        scene.frame_set(frame)
        if frame%32==0:
            update()
        for o in affected:
            sampled[o].append((0.,0.,0.) if o.hide_render else tuple(o.scale))
    for o in affected:
        for f in list(curves(o)):
            if f.data_path in {"hide_render","hide_viewport"}:
                f.mute = True
        o.hide_render = o.hide_viewport = False
        for frame,value in zip(frames,sampled[o]):
            o.scale = value
            o.keyframe_insert(data_path="scale",frame=frame)
        for f in curves(o):
            if f.data_path=="scale":
                for k in f.keyframe_points:
                    k.interpolation = "CONSTANT"
    scene.frame_set(frames[0])
    return {o.name for o in affected}


def document(path,steps):
    with path.open("rb") as f:
        header = f.read(20)
        magic,version,size,length,kind = struct.unpack("<4sIIII",header)
        if magic!=b"glTF" or version!=2 or size!=path.stat().st_size or kind!=0x4E4F534A:
            raise ValueError("Invalid GLB")
        data = json.loads(f.read(length))
        if not steps:
            return data
        tail = f.read()
    # Blender may choose LINEAR during force sampling. Preserve discrete visibility.
    for clip in data.get("animations",[]):
        for channel in clip["channels"]:
            target = channel["target"]
            if target["path"]=="scale" and data["nodes"][target["node"]].get("name") in steps:
                clip["samplers"][channel["sampler"]]["interpolation"] = "STEP"
    raw = json.dumps(data,separators=(",",":")).encode()
    raw += b" "*(-len(raw)%4)
    with path.open("wb") as f:
        f.write(struct.pack("<4sIIII",magic,version,20+len(raw)+len(tail),len(raw),kind))
        f.write(raw)
        f.write(tail)
    return data


def realize_nodes(objects):
    """Keep the original node group intact, including shared groups and animation."""
    import bpy
    group = None
    for obj in objects:
        if obj.type!="MESH" or not any(m.type=="NODES" and m.show_render for m in obj.modifiers):
            continue
        if group is None:
            group = bpy.data.node_groups.new("Export instances","GeometryNodeTree")
            for direction in ("INPUT","OUTPUT"):
                group.interface.new_socket(name="Geometry",in_out=direction,socket_type="NodeSocketGeometry")
            source = group.nodes.new("NodeGroupInput")
            realize = group.nodes.new("GeometryNodeRealizeInstances")
            output = group.nodes.new("NodeGroupOutput")
            group.links.new(source.outputs[0],realize.inputs[0])
            group.links.new(realize.outputs[0],output.inputs[0])
        obj.modifiers.new("Export instances","NODES").node_group = group


def collection_members(scene):
    visible = set()
    def visit(collection):
        if not collection.hide_render:
            visible.update(collection.objects)
            for child in collection.children:
                visit(child)
    visit(scene.collection)
    return visible


def source_inventory(scene):
    import bpy
    visible = collection_members(scene)
    graph = bpy.context.evaluated_depsgraph_get()
    # Do not call to_mesh() while traversing the dependency graph. Evaluating a
    # curve can create transient geometry and invalidate the instance iterator.
    evaluated = [obj.evaluated_get(graph) for obj in visible
                 if not obj.hide_render and obj.type in PARTS]
    for instance in graph.object_instances:
        if not instance.is_instance or not instance.parent:
            continue
        if instance.parent.original not in visible or instance.parent.hide_render:
            continue
        obj = instance.object
        # A text/curve also exposes its own tessellation as a pseudo-instance.
        original = obj.original
        if original == instance.parent.original and original.type in {"CURVE","FONT","SURFACE","META"}:
            continue
        if not obj.hide_render and obj.type in PARTS:
            evaluated.append(original.evaluated_get(graph))
    counts = {}
    for obj in evaluated:
        mesh = obj.to_mesh()
        try:
            if mesh and mesh.polygons:
                counts.setdefault(obj.original.name,[]).append(len(mesh.loop_triangles))
        finally:
            obj.to_mesh_clear()
    return counts


def inventory(scene):
    meshes = [o.data for o in scene.objects if o.type=="MESH"]
    return len(meshes),sum(len(mesh.loop_triangles) for mesh in meshes)


def verify(path,report,samples,rate,update):
    import bpy
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.fps,s.render.fps_base = rate
    bpy.ops.import_scene.gltf(filepath=str(path),disable_bone_shape=True)
    update()
    report["import_meshes"],report["import_triangles"] = inventory(s)
    if (report["meshes"],report["triangles"])!=inventory(s):
        return "Mesh or triangle count changed on import."
    worst = 0.
    for frame,positions in samples.items():
        s.frame_set(frame)
        for name,(xyz,hidden) in positions.items():
            obj = s.objects.get(name)
            if not obj:
                return "Object missing after import: "+name
            distance = (obj.matrix_world.translation-Vector(xyz)).length
            worst = max(worst,distance)
            report["max_error_m"] = worst
            if distance>.001:
                return f"Position mismatch: {name}, frame {frame}."
            if hidden is not None and hidden!=(max(map(abs,obj.scale))<1e-6):
                return f"Visibility mismatch: {name}, frame {frame}."
    return None


def export(folder,tmp,j,s,update):
    import bpy
    from export_io import atomic
    path = tmp/"model.glb"
    rate = (s.render.fps,s.render.fps_base)
    members = collection_members(s)
    objects = [o for o in s.objects if o in members and o.name not in j["exclude_objects"]]
    report = dict(profile=j["profile"],simplifications=losses(s,objects),warnings=[],
                  bake_materials=j.get("bake_materials",True),baked=[])
    # glTF has no Blender light-linking semantics. Keep the studio exclusions
    # in the sidecar so a comparison render can restore the original lighting.
    report["light_links"] = []
    for light in objects:
        if light.type!="LIGHT" or light.hide_render or not j["lights"]:
            continue
        for kind in ("receiver_collection","blocker_collection"):
            collection = getattr(light.light_linking,kind,None)
            if not collection:
                continue
            report["simplifications"].append(f"Light linking omitted: {light.name} / {collection.name}")
            for target,link in zip(collection.objects,collection.collection_objects):
                report["light_links"].append(dict(light=light.name,kind=kind,object=target.name,
                                                  state=link.light_linking.link_state))
    update(stage="preparing")
    for image in bpy.data.images:
        if image.type not in {"IMAGE","UV_TEST"} or not image.users:
            continue
        w,h = image.size
        limit = j.get("texture_max_size")
        if limit and max(w,h)>limit:
            ratio = limit/max(w,h)
            image.scale(max(1,round(w*ratio)),max(1,round(h*ratio)))
    steps = set()
    samples = {}
    if j["animation"]:
        s.frame_start,s.frame_end = j["frame_start"],j["frame_end"]
        frames = range(s.frame_start,s.frame_end+1)
        steps = visibility(s,objects,frames,update)
        # Compare all short clips and distributed samples on long timelines.
        for i in sorted({round(k*(len(frames)-1)/min(23,max(1,len(frames)-1))) for k in range(min(24,len(frames)))}):
            s.frame_set(frames[i])
            samples[frames[i]] = {o.name:(tuple(o.matrix_world.translation),
                                  max(map(abs,o.scale))<1e-6 if o.name in steps else None)
                                  for o in objects if not o.hide_render and o.type in PARTS|{"EMPTY","CAMERA","LIGHT"}
                                  and (o.type!="CAMERA" or j["cameras"]) and (o.type!="LIGHT" or j["lights"])}
        s.frame_set(frames[0])
    for name in j["exclude_objects"]:
        s.objects[name].hide_render = True
    realize_nodes(objects)
    source = source_inventory(s)
    if report["bake_materials"]:
        from export_bake import bake
        bake(s,objects,j,report,update)
    report.update(source_meshes=sum(map(len,source.values())),
                  source_triangles=sum(sum(v) for v in source.values()))
    update(stage="exporting")
    bpy.ops.export_scene.gltf(filepath=str(path),export_format="GLB",use_active_scene=True,
        use_renderable=True,export_apply=True,export_cameras=j["cameras"],export_lights=j["lights"],
        export_image_format="JPEG" if j["profile"]=="web" else "AUTO",
        export_jpeg_quality=85,export_image_quality=85,export_draco_mesh_compression_enable=j["compress"],
        export_animations=j["animation"],export_animation_mode="SCENE",export_anim_scene_split_object=False,
        export_force_sampling=True,export_frame_range=True,export_anim_slide_to_zero=False)
    data = document(path,steps)
    meshes = [data["meshes"][n["mesh"]] for n in data.get("nodes",[]) if "mesh" in n]
    triangles = sum(data["accessors"][p["indices"]]["count"]//3 for m in meshes for p in m["primitives"]
                    if p.get("mode",4)==4)
    report.update(objects=len(data.get("nodes",[])),meshes=len(meshes),triangles=triangles,
                  materials=len(data.get("materials",[])),textures=len(data.get("images",[])),
                  bytes=path.stat().st_size,clips=len(data.get("animations",[])),checked_frames=list(samples))
    if report["bytes"]>=50_000_000:
        report["warnings"].append("File >= 50 MB")
    if triangles>=500000:
        report["warnings"].append("At least 500000 triangles")
    update(stage="verifying")
    morphs = {o.name for o in objects if not o.hide_render and has_tracks(getattr(o.data,"shape_keys",None))}
    problem = verify(path,report,samples,rate,update)
    if (len(meshes),triangles)!=(report["source_meshes"],report["source_triangles"]):
        names = {node.get("name") for node in data.get("nodes",[]) if "mesh" in node}
        missing = sorted(source.keys()-names)
        report["missing_objects"] = missing
        problem = "Evaluated source geometry differs from GLB. "+", ".join(missing)[:280]
    if j["animation"]:
        weights = {data["nodes"][ch["target"]["node"]].get("name") for clip in data.get("animations",[])
                   for ch in clip["channels"] if ch["target"]["path"]=="weights"}
        if morphs-weights:
            problem = "Missing animated shape keys: "+", ".join(sorted(morphs-weights))[:280]
    if j["animation"] and report["clips"]!=1:
        problem = "Expected one animation clip."
    report["error"] = problem
    atomic(folder/"report.json",report)
    update(report=dict(report,light_links=report["light_links"][:8],
                       evaluated_for_bake=report.get("evaluated_for_bake",[])[:8],
                       simplifications=report["simplifications"][:8],
                       baked=report.get("baked",[])[:8],missing_objects=report.get("missing_objects",[])[:8]))
    if problem:
        raise ValueError(problem)
    target = folder/(folder.name+".glb")
    if target.exists():
        raise FileExistsError()
    os.replace(path,target)
    update(done=1,stage="verified",output="exports/"+folder.name+"/"+target.name)
