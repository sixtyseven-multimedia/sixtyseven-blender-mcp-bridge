"""Paired image measurements with fixed camera, seed and top-left ROIs."""
from pathlib import Path
import bpy, math, sys, tempfile, warnings, json, base64
from uuid import uuid4
from mathutils import Vector
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path("blender_addon").resolve()))
from blender_chatgpt_bridge.dispatcher import BridgeContext,dispatch
warnings.simplefilter("error",DeprecationWarning)
root=Path("docs/evidence/h10")
root.mkdir(parents=True,exist_ok=True)
L,A,C="manage_lighting","manage_atmosphere","configure_compositor"
def call(op,**args):
    return dispatch(op,args,ctx)
def change(op,action,**kw):
    before=call(op,action="get")
    return call(op,action=action,operation_id=uuid4().hex,expected_session_id=str(uuid4()),
                expected_revision=before["revision"],**kw)
def roi(x,y,w,h):
    return dict(x0=x-w,y0=y-h,x1=x+w,y1=y+h,sharpness=True)
def shoot(name,mode="scene"):
    bpy.context.view_layer.update()
    r=call("render_preview",view_mode=mode,width=256,height=256,samples=12,format="png",stats=True,
           rois=[roi(.32,.49,.06,.06),roi(.68,.49,.06,.06),roi(.5,.8,.04,.05),
                 roi(.32,.49,.12,.13),roi(.45,.5,.018,.03),roi(.88,.85,.04,.04),roi(.42,.50,.009,.025),roi(.32,.65,.025,.014)])
    (root/(engine+"_"+name+".png")).write_bytes(base64.b64decode(r["image_base64"]))
    record[name]=dict(ms=r["render_duration_ms"],**r["stats"])
    (root/"images.json").write_text(json.dumps(report,indent=2))
    print(engine,name,round(r["stats"]["mean_luma"],4),flush=True)
def material(obj,color):
    m=bpy.data.materials.new(obj.name)
    obj.data.materials.append(m)
    shader=m.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value=(*color,1)
    return shader

report={}
with tempfile.TemporaryDirectory() as temp:
    ctx=BridgeContext(project_root=temp,temp_dir=temp)
    for engine in ("BLENDER_EEVEE","CYCLES"):
        record=report[engine]={}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s=bpy.context.scene
        s.render.engine=engine
        s.cycles.seed=42
        s.view_settings.view_transform="AgX"
        s.world=bpy.data.worlds.new("World")
        s.world.node_tree.nodes.get("Background").inputs[1].default_value=.05
        bpy.ops.mesh.primitive_plane_add(size=24)
        floor=bpy.context.object
        material(floor,(.7,.7,.7))
        for x in (-1,1):
            bpy.ops.mesh.primitive_cube_add(size=1,location=(x,0,.5))
            o=bpy.context.object
            if x<0:
                left=o
                red=material(o,(.9,.015,.01))
            else:
                right=o
                material(o,(.3,.3,.3))
        camera=(0,-7,3)
        rot=(Vector((0,0,.5))-Vector(camera)).to_track_quat("-Z","Y").to_euler()
        call("create_or_update_camera",camera_name="Cam",location=list(camera),rotation_euler=list(rot),lens_mm=48)
        call("create_light",name="Key",light_type="area",location=[0,-2,4],size=2,energy=350)
        shoot("base")
        change(L,"set_linking",light="Key",receivers=[left.name])
        shoot("linked")
        change(L,"clear_linking",light="Key")
        shoot("neutral","lighting")
        call("create_or_update_camera",camera_name="Cam",dof_enabled=True,dof_fstop=.3,dof_focus_distance_m=6.9)
        shoot("focus")
        call("create_or_update_camera",camera_name="Cam",dof_focus_distance_m=1.5)
        shoot("blur")
        call("create_or_update_camera",camera_name="Cam",dof_enabled=False)
        change(L,"rig_create",name="Test",rig="three_point",targets=[left.name,right.name])
        shoot("rig1")
        change(L,"rig_create",name="Test",rig="three_point",targets=[left.name,right.name])
        shoot("rig2")
        change(L,"rig_remove",name="Test")
        call("update_light",name="Key",energy=0)
        for elevation in [15,60]:
            change(A,"set_sky",sun_elevation_deg=elevation,sun_rotation_deg=55,strength=.025,
                   sun_intensity=2,add_sun_light=True)
            shoot("sky"+str(elevation))
        change(A,"local_fog_create",name="Mist",size=[5,4,3],density=.08)
        shoot("local")
        change(A,"local_fog_remove",name="Mist")
        change(A,"remove")
        call("create_light",name="Spot",light_type="spot",location=[0,0,3],energy=150,spot_size=.45)
        change(A,"light_shafts",name="Beam",light="Spot",density=.12)
        shoot("shafts")
        change(A,"local_fog_remove",name="Beam")
        call("update_light",name="Spot",energy=0)
        shoot("dark")
        left.hide_render=True
        change(A,"emissive_volume",name="Glow",target=left.name,strength=2,color=[1,.25,.04])
        shoot("volume")
        change(C,"set_bloom",strength=.08,threshold=.2,size=.45)
        shoot("volume_glow")
        change(C,"remove")
        change(A,"local_fog_remove",name="Glow")
        left.hide_render=False
        red.inputs["Emission Color"].default_value=(1,.5,.1,1)
        red.inputs["Emission Strength"].default_value=6
        shoot("bright")
        change(C,"set_bloom",type="fog_glow",strength=.5,threshold=.7,size=.4)
        shoot("glow")
        change(C,"remove")
        change(L,"set_ray_visibility",targets=[left.name],camera=False)
        shoot("hidden")
