"""glTF scene export and independent import verification in the isolated worker."""
import json
import os
import struct

PARTS = {"MESH","CURVE","FONT","SURFACE","META"}


def has_tracks(data):
    ad = getattr(data,"animation_data",None)
    return bool(ad and (ad.action or ad.drivers or ad.nla_tracks))


def animated(scene):
    return any(has_tracks(o) or has_tracks(o.data) or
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
    notes = set()
    if scene.world:
        notes.add("World: "+scene.world.name)
        if scene.world.node_tree and any(n.type in {"VOLUME_PRINCIPLED","VOLUME_SCATTER","VOLUME_ABSORPTION"}
                                         for n in scene.world.node_tree.nodes):
            notes.add("Fog: "+scene.world.name)
    if getattr(scene,"compositing_node_group",None):
        notes.add("Compositor: "+scene.compositing_node_group.name)
    for o in objects:
        if o.type=="LIGHT" and o.data.type=="AREA":
            notes.add("Area light unsupported: "+o.name)
        if o.type in {"LIGHT","CAMERA"} and has_tracks(o.data):
            paths = [f.data_path for f in curves(o.data)]
            paths.extend(f.data_path for f in o.data.animation_data.drivers)
            for path in paths or ["light or camera data"]:
                notes.add(f"Animation: {o.name} {path}")
        for slot in o.material_slots:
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


def inventory(scene):
    meshes = [o.data for o in scene.objects if o.type=="MESH"]
    return len(meshes),sum(len(mesh.loop_triangles) for mesh in meshes)


def verify(path,report,samples,rate,update):
    import bpy
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.fps,s.render.fps_base = rate
    bpy.ops.import_scene.gltf(filepath=str(path))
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
    objects = [o for o in s.objects if o.name not in j["exclude_objects"]]
    report = dict(profile=j["profile"],simplifications=losses(s,objects),warnings=[])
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
    problem = verify(path,report,samples,rate,update)
    if j["animation"] and report["clips"]!=1:
        problem = "Expected one animation clip."
    report["error"] = problem
    atomic(folder/"report.json",report)
    update(report=dict(report,simplifications=report["simplifications"][:8]))
    if problem:
        raise ValueError(problem)
    target = folder/(folder.name+".glb")
    if target.exists():
        raise FileExistsError()
    os.replace(path,target)
    update(done=1,stage="verified",output="exports/"+folder.name+"/"+target.name)
