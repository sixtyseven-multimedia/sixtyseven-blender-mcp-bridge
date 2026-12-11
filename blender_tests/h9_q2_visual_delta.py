"""Factory-only Q2 delta swatches. Geometry is a native test fixture; all shading and renders use HTTP tools."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen
from uuid import uuid4

import bpy
from mathutils import Vector

assert bpy.app.background and not bpy.data.filepath
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"blender_addon"))
from blender_chatgpt_bridge import bridge_server
from blender_chatgpt_bridge.protocol import PROTOCOL_VERSION

out = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
out.mkdir(parents=True,exist_ok=True)
token = uuid4().hex
controller = bridge_server.start_bridge(0, token, str(out), 30, 120)
url = f"http://127.0.0.1:{controller.server.server_address[1]}/v1/commands"
pool = ThreadPoolExecutor(1)
scene = bpy.context.scene
evidence = {"transport":"isolated Blender HTTP /v1/commands", "build":bpy.app.build_hash.decode(), "scenes":{}}


def send(operation,args):
    packet={"protocol_version":PROTOCOL_VERSION,"operation":operation,"args":args,"request_id":str(uuid4())}
    request=Request(url,data=json.dumps(packet).encode(),headers={"Authorization":"Bearer "+token,
                    "Content-Type":"application/json"})
    with urlopen(request,timeout=125) as response:
        reply=json.load(response)
    assert reply["ok"], reply
    return reply["result"]


def call(operation,**args):
    future=pool.submit(send,operation,args)
    while not future.done():
        controller.execute_pending()
        time.sleep(.005)
    return future.result()


def change(operation,**args):
    return call(operation,operation_id=uuid4().hex,expected_session_id=session,**args)


def material(name,**settings):
    call("create_or_update_material",material_name=name,**settings)
    return name


def graph(name):
    offset = 0
    pages = []
    while True:
        page=call("get_material_graph",material_name=name,include_props=True,limit=8,offset=offset)
        pages.append(page)
        if page["next_offset"] is None:
            return pages
        offset=page["next_offset"]


def patch(name,ops):
    return change("edit_material_graph",target_kind="material",target_name=name,
                  expected_revision=graph(name)[0]["graph_revision"],ops=ops)


def box(name,loc,dimensions,shader):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object
    obj.name=name
    for v in obj.data.vertices:
        for i in range(3):
            v.co[i]*=dimensions[i]
    obj.data.update()
    call("assign_material",object_name=name,material_name=shader)
    return obj


def lamp(name,loc,target,power,size,size_y):
    data=bpy.data.lights.new(name,"AREA")
    data.shape="RECTANGLE"
    data.energy=power
    data.size=size
    data.size_y=size_y
    obj=bpy.data.objects.new(name,data)
    scene.collection.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
    return obj


def camera(pos,target,lens):
    obj=scene.camera
    obj.location=pos
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
    obj.data.lens=lens


def render(name,width=1000,height=620):
    result=call("render_preview",width=width,height=height,samples=32,format="png",camera_name=scene.camera.name)
    (out/f"{name}.png").write_bytes(base64.b64decode(result["image_base64"]))
    evidence["scenes"][name]={"width":width,"height":height,"samples":32,"camera":list(scene.camera.location),
                              "rotation":list(scene.camera.rotation_euler),"lens":scene.camera.data.lens,
                              "file":f"{name}.png","origin":"bridge render_preview"}


def glass():
    dark=material("Background dark",base_color=[.015,.022,.035,1],roughness=.83)
    light=material("Background warm",base_color=[.76,.66,.54,1],roughness=.83)
    thin=material("Thin glass",base_color=[1,1,1,1],roughness=.035,ior=1.5,transmission_weight=1,thin_wall=True)
    thick=material("Volume glass",base_color=[1,1,1,1],roughness=.035,ior=1.5,transmission_weight=1)
    patch(thick,[
        {"op":"add_node","node":"Volume absorption","type":"ShaderNodeVolumeAbsorption",
         "values":[{"socket":"Color","color":[.10,.66,.76,1]},{"socket":"Density","number":1.8}]},
        {"op":"link","from_node":"Volume absorption","from_socket":"Volume","to_node":"Material Output","to_socket":"Volume"}])
    thin_obj=box("Pane 4 mm",(-.56,0,.60),(1,.004,1.12),thin)
    thick_obj=box("Block 220 mm",(.56,0,.60),(1,.22,1.12),thick)
    for obj,width in ((thin_obj,.0015),(thick_obj,.03)):
        bevel=obj.modifiers.new("Optical edge","BEVEL")
        bevel.width=width
        bevel.segments=4
    box("Neutral floor",(0,.1,-.025),(5,5,.05),dark)
    for y,z in ((.8,.12),(.85,.38),(.90,.64),(.95,.90),(1,1.16)):
        box(f"Background light {z}",(0,y,z),(3.3,.018,.12),light)
        box(f"Background dark {z}",(0,y,z+.12),(3.3,.018,.12),dark)
    lamp("Reflection strip",(-1.7,-2.1,2.1),(0,0,.6),135,2.3,.22)
    lamp("Back fill",(1.6,.35,1.95),(0,.7,.5),155,2,1.1)
    camera((.60,-4.65,1.58),(0,0,.60),70)
    render("glass-controlled")
    camera((2.72,-4.10,1.45),(0,.04,.57),73)
    render("glass-oblique")
    lamp("Thin pane reflected strip",(.85,-2.55,.47),(-.56,0,.60),55,.24,1.29)
    camera((-1.90,-2.75,.78),(-.56,0,.61),73)
    render("glass-thin-detail",900,860)
    camera((1.78,-2.65,1.03),(.56,0,.60),73)
    render("glass-volume-detail",900,860)

    evidence["glass"]={"units":"meters","thin_thickness":.004,"volume_thickness":.22,
                       "contrast_reference":"horizontal alternating light and dark bars behind both specimens",
                       "material_graphs":{name:graph(name) for name in (thin,thick)}}


def steel():
    for obj in list(scene.objects):
        if obj != scene.camera:
            bpy.data.objects.remove(obj,do_unlink=True)
    brushed=material("Brushed steel",base_color=[.54,.56,.58,1],metallic=1,roughness=.27,anisotropic=.76)
    control=material("Smooth steel control",base_color=[.54,.56,.58,1],metallic=1,roughness=.27)
    patch(brushed,[
        {"op":"add_node","node":"Brushing","type":"ShaderNodeTexWave",
         "values":[{"socket":"Scale","number":42},{"socket":"Distortion","number":.25}]},
        {"op":"add_node","node":"Micro relief","type":"ShaderNodeBump",
         "values":[{"socket":"Strength","number":.23},{"socket":"Distance","number":.006}]},
        {"op":"link","from_node":"Brushing","from_socket":"Fac","to_node":"Micro relief","to_socket":"Height"},
        {"op":"link","from_node":"Micro relief","from_socket":"Normal","to_node":"Principled BSDF","to_socket":"Normal"}])
    for name,x,shader in (("Reference",-.58,control),("Brushed",.58,brushed)):
        coupon=box(name,(x,0,.05),(1.05,1.55,.09),shader)
        bevel=coupon.modifiers.new("Coupon edge","BEVEL")
        bevel.width=.035
        bevel.segments=4
    lamp("Large specular band",(-1.9,-1.7,2.25),(0,0,0),185,.40,2.9)
    lamp("Soft return",(1.4,1.4,2.7),(0,0,0),90,2,1.1)
    camera((.05,-2.3,2.85),(0,.04,.04),61)
    render("steel-pair")
    camera((.63,-1.37,1.47),(.60,-.04,.05),69)
    render("steel-close")
    evidence["steel"]={"brush_scale":42,"strength":.23,"bump_distance":.006,"anisotropy":.76,
                       "material_graphs":{name:graph(name) for name in (brushed,control)}}


try:
    session=call("get_status")["session_id"]
    for obj in list(scene.objects):
        if obj != scene.camera:
            bpy.data.objects.remove(obj,do_unlink=True)
    current=call("configure_render",action="get")
    evidence["render_settings"]=change("configure_render",action="set",expected_revision=current["render_revision"],
                                      engine="CYCLES",view_transform="AgX",cycles_max_bounces=12,
                                      cycles_transmission_bounces=10,cycles_denoise=True)
    scene.render.threads_mode="FIXED"
    scene.render.threads=6
    glass()
    steel()
    (out/"material-evidence.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
finally:
    pool.shutdown()
    bridge_server.stop_bridge()
