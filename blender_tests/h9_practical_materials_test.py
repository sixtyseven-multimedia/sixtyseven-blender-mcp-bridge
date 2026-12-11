"""H9 isolated calibration renders for paint, metal, emission, glass and texture."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

import bpy

assert bpy.app.background and not bpy.data.filepath
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.graph_codec import graph_revision
from blender_chatgpt_bridge.operations.graph_editing import BlenderGraph


session = str(uuid4())
context = BridgeContext()
directory = root / "docs" / "evidence" / "h9" / "P-01-P-12"
scene = bpy.context.scene
evidence = {}


def call(operation, **args):
    return dispatch(operation,args,context)


def write(operation, **args):
    return call(operation,operation_id=uuid4().hex,expected_session_id=session,**args)


def material(key,name,**params):
    fields = {"params":json.dumps(params)} if params else {}
    return write("material_library",action="instantiate",definition_name=key,material_name=name,**fields)


def evidence_for(number, name, geometry, *, backgrounds="neutral_gray", engines=("cycles",)):
    result = []
    for engine in engines:
        for light in ("studio_neutral","backlit_glass","dark_room_emissive"):
            args = dict(view_mode="material",material_names=[name] if isinstance(name,str) else name,
                        geometry=geometry,lighting=light,engine=engine,background=backgrounds,
                        samples=4,width=192,height=144,format="png")
            preview = call("render_preview",**args)
            filename = f"P{number:02}-{geometry}-{engine}-{light}.png"
            payload = base64.b64decode(preview["image_base64"])
            (directory/filename).write_bytes(payload)
            result.append(dict(image=filename,sha256=hashlib.sha256(payload).hexdigest(),
                               lighting=light, engine=engine, statistics=preview["statistics"]["materials"]))
    evidence.setdefault(str(number),[]).extend(result)
    return result


def analyzed(name):
    result = call("analyze_material",target_name=name,finding_limit=64)
    assert not [item for item in result["findings"] if item["severity"]=="error"],result
    return {item["rule_id"] for item in result["findings"]}


def graph_patch(name, ops):
    owner = bpy.data.materials[name]
    graph = BlenderGraph(bpy,owner,"material",owner.node_tree.name)
    before = graph_revision(graph.snapshot())
    dry = write("edit_material_graph",target_kind="material",target_name=name,
                expected_revision=before,validate_only=True,ops=ops)
    assert graph_revision(graph.snapshot()) == before
    applied = write("edit_material_graph",target_kind="material",target_name=name,
                    expected_revision=before,ops=ops)
    assert dry["revision_after"] == applied["revision_after"]
    return graph


def basic_materials():
    call("create_or_update_material",material_name="Calibration Paint",base_color=[0.35,0.023,0.036,1],
         metallic=0.65,roughness=0.27,coat_weight=0.92,coat_roughness=0.08)
    analyzed("Calibration Paint")
    evidence_for(1,"Calibration Paint","chamfered_box")
    evidence_for(1,"Calibration Paint","sphere")

    material("metal_polished","Calibration Chrome",roughness=.055)
    world = scene.world
    try:
        scene.world = None
        assert "CONTEXT_METAL_WORLD" in analyzed("Calibration Chrome")
    finally:
        scene.world = world
    assert "CONTEXT_METAL_WORLD" not in analyzed("Calibration Chrome")
    evidence_for(2,"Calibration Chrome","cylinder")
    evidence_for(2,"Calibration Chrome","torus")

    gold = [0.83,0.51,0.18]
    material("metal_polished","Calibration Gold",base_color=gold,roughness=.18)
    raw = bpy.data.materials.new("Calibration Gold comparator")
    tree = raw.node_tree
    metallic = tree.nodes.new("ShaderNodeBsdfMetallic")
    metallic.inputs["Base Color"].default_value = (*gold,1)
    metallic.inputs["Roughness"].default_value = .18
    tree.links.new(metallic.outputs[0],tree.nodes["Material Output"].inputs["Surface"])
    tree.nodes.remove(tree.nodes["Principled BSDF"])
    compared = evidence_for(3,["Calibration Gold",raw.name],"sphere")
    for result in compared:
        primary, comparator = result["statistics"]
        assert max(abs(a-b) for a,b in zip(primary["mean_rgb"],comparator["mean_rgb"])) < 0.18
    analyzed("Calibration Gold")

    material("translucent_diffuser","Calibration Warm Dome",base_color=[.74,.34,.11])
    graph_patch("Calibration Warm Dome",[
        {"op":"set_values","node":"Principled BSDF","values":[
            {"socket":"Emission Color","color":[1,.35,.065,1]},
            {"socket":"Emission Strength","number":1.1}]}])
    dome = evidence_for(4,"Calibration Warm Dome","sphere")
    assert all(item["statistics"][0]["light_clip_fraction"] < 0.1 for item in dome)
    analyzed("Calibration Warm Dome")

    material("glass_clear","Calibration Thin Glass")
    material("glass_clear","Calibration Volume Glass")
    graph_patch("Calibration Thin Glass",[
        {"op":"set_values","node":"Principled BSDF","values":[{"socket":"Thin Wall","boolean":True}]}])
    graph_patch("Calibration Volume Glass",[
        {"op":"add_node","node":"Absorption","type":"ShaderNodeVolumeAbsorption",
         "values":[{"socket":"Color","color":[.35,.8,.96,1]},{"socket":"Density","number":.25}]},
        {"op":"link","from_node":"Absorption","from_socket":"Volume","to_node":"Material Output","to_socket":"Volume"}])
    evidence_for(5,["Calibration Thin Glass","Calibration Volume Glass"],"sphere",
                 backgrounds="checker",engines=("cycles","eevee"))
    analyzed("Calibration Thin Glass")
    analyzed("Calibration Volume Glass")
    material("glass_frosted","Calibration Frosted")
    evidence_for(6,["Calibration Thin Glass","Calibration Frosted"],"curved_panel",backgrounds="checker")
    analyzed("Calibration Frosted")


def index_zones(obj, names, selection):
    from blender_chatgpt_bridge.revision import mesh_revision, tag_revision
    for name in names:
        current = call("manage_material_slots",action="list",object_name=obj.name)
        write("manage_material_slots",action="add_slot",object_name=obj.name,
              expected_slots_revision=current["slots_revision"],material_name=name)
    for index,name in enumerate(names):
        tag = f"zone_{index}"
        chosen = [f.index for f in obj.data.polygons if selection(f)==index]
        assert chosen
        write("tag_elements",name=obj.name,tag=tag,tag_action="set",
              selection={"domain":"faces","criteria":[{"by":"indices","indices":chosen}]},
              expected_mesh_revision=mesh_revision(obj.data),expected_tag_revision=tag_revision(obj.data))
        old = call("manage_material_slots",action="list",object_name=obj.name)
        write("manage_material_slots",action="assign_faces",object_name=obj.name,face_tag=tag,slot_index=index,
              expected_slots_revision=old["slots_revision"],expected_mesh_revision=old["mesh_revision"],
              expected_tag_revision=old["tag_revision"])
    result = call("manage_material_slots",action="list",object_name=obj.name)
    assert sum(slot["face_count"] for slot in result["slots"]) == len(obj.data.polygons)
    return result


def rigged_object(number,obj,*,close=False):
    from mathutils import Vector
    for item in scene.objects:
        item.hide_render = item != obj
    camera = scene.camera
    camera.hide_render = False
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 1.55 if close else 2.85
    scene.render.engine = "CYCLES"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    result = []
    for label, pos, lamp_position, power in [
        ("studio",(0,-5,0),(-2,-3,3),220), ("rake",(2,-5,2),(4,-2,1.3),240), ("low",(0.4,-5,0),(0,-2,-2),42),
    ]:
        camera.location = pos
        camera.rotation_euler = (-Vector(pos)).to_track_quat("-Z","Y").to_euler()
        light = scene.objects.get("Calibration Area")
        if light is None:
            data = bpy.data.lights.new("Calibration Area","AREA")
            light = bpy.data.objects.new(data.name,data)
            scene.collection.objects.link(light)
        light.hide_render = False
        light.location = lamp_position
        light.rotation_euler = (-Vector(lamp_position)).to_track_quat("-Z","Y").to_euler()
        light.data.energy = power
        light.data.size = 2
        preview = call("render_preview",width=224,height=180,samples=6,format="png",camera_name=camera.name)
        filename = f"P{number:02}-{label}" + ("-close" if close else "") + ".png"
        payload = base64.b64decode(preview["image_base64"])
        (directory/filename).write_bytes(payload)
        result.append(dict(image=filename,sha256=hashlib.sha256(payload).hexdigest(),
                           lighting=label,engine="cycles"))
    evidence.setdefault(str(number),[]).extend(result)


def zones_and_uv():
    import math
    from blender_chatgpt_bridge.preview_geometry import grid_mesh, geometry

    def authored_mesh(name):
        mesh = bpy.data.meshes.new(name)
        obj = bpy.data.objects.new(name,mesh)
        scene.collection.objects.link(obj)
        return obj,mesh

    def star(angle):
        return 0.41 + 0.16 * math.cos(5*angle-math.pi/2)

    def dome(u,v):
        angle = math.tau*u
        radius = .001+.999*v
        relief = .08 if radius < star(angle) else 0
        return radius*math.cos(angle), -.55*math.sqrt(max(0,1-radius**2))-relief, radius*math.sin(angle)

    body,mesh = authored_mesh("Calibration Star Dome")
    grid_mesh(mesh,dome,60,24)
    material("paint_solid","Calibration Dome Red",base_color=[.43,.018,.03])
    material("emissive_panel","Calibration Star Emission")
    zones = index_zones(body,["Calibration Dome Red","Calibration Star Emission"],
                        lambda f:int(math.hypot(f.center.x,f.center.z)<star(math.atan2(f.center.z,f.center.x))))
    evidence["7-zone-counts"] = [slot["face_count"] for slot in zones["slots"]]
    rigged_object(7,body)
    analyzed("Calibration Star Emission")

    def record(u,v):
        angle = math.tau*u
        radius = .001+.999*v
        cut = 0 if radius < .31 else .008*math.cos(math.tau*30*radius)
        return radius*math.cos(angle), cut, radius*math.sin(angle)

    body,mesh = authored_mesh("Calibration Record")
    grid_mesh(mesh,record,60,66)
    material("plastic_glossy","Calibration Record Groove",base_color=[.021,.028,.03],roughness=.22)
    material("paint_solid","Calibration Record Label",base_color=[.24,.14,.026])
    zones = index_zones(body,["Calibration Record Groove","Calibration Record Label"],
                        lambda f:int(math.hypot(f.center.x,f.center.z)<.31))
    evidence["9-zone-counts"] = [slot["face_count"] for slot in zones["slots"]]
    rigged_object(9,body)
    rigged_object(9,body,close=True)
    analyzed("Calibration Record Groove")

    body,mesh = authored_mesh("Calibration Wood Panel")
    geometry(mesh,"curved_panel")
    material("wood_procedural","Calibration Wood")
    mesh.materials.append(bpy.data.materials["Calibration Wood"])
    before = call("manage_uv",action="list_layers",object_name=body.name)
    write("manage_uv",action="project",object_name=body.name,expected_mesh_revision=before["mesh_revision"],
          layer="Bridge UV",method="planar",axis="y",scale=[.25,.48],offset_uv=[.5,.5])
    graph_patch("Calibration Wood",[
        {"op":"add_node","node":"Panel UV","type":"ShaderNodeUVMap","props":[{"name":"uv_map","text":"Bridge UV"}]},
        {"op":"link","from_node":"Panel UV","from_socket":"UV","to_node":"Surface Pattern","to_socket":"Vector"}])
    result = call("manage_uv",action="analyze",object_name=body.name,layer="Bridge UV")
    assert result["texel_density_px_per_m"] > 0 and result["stretch"]["p95"] > 0
    evidence["11-uv"] = result
    rigged_object(11,body)
    analyzed("Calibration Wood")


directory.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as work:
    context.temp_dir = work
    basic_materials()
    zones_and_uv()
    (directory/"report.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
print("PASS: P-1 to P-7, P-9 and P-11 calibration, material analysis and geometry probes")
