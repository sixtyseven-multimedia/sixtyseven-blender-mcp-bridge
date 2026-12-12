"""Paired direct vs indirect and chrome reflection studies for H10."""
import bpy,sys,math,tempfile,json,base64,warnings
from pathlib import Path
from uuid import uuid4
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path("blender_addon").resolve()))
from blender_chatgpt_bridge.dispatcher import BridgeContext,dispatch
warnings.simplefilter("error", DeprecationWarning)
root=Path("docs/evidence/h10")
root.mkdir(parents=True,exist_ok=True)
L,C="manage_lighting","configure_compositor"
def call(op,**args):
    return dispatch(op,args,ctx)
def change(op,action,**kw):
    return call(op,action=action,operation_id=uuid4().hex,expected_session_id=str(uuid4()),
                expected_revision=call(op,action="get")["revision"],**kw)
def box(x,y,r):
    return dict(x0=x-r,y0=y-r,x1=x+r,y1=y+r)
def shoot(name):
    bpy.context.view_layer.update()
    result=call("render_preview",width=256,height=256,samples=16,format="png",stats=True,
                rois=[box(.5,.5,.08),box(.15,.15,.04),box(.78,.5,.04),box(.5,.35,.025),box(.5,.85,.025),box(.5,.55,.018),box(.65,.55,.018),box(.5,.5,.025)])
    (root/(engine+"_"+name+".png")).write_bytes(base64.b64decode(result["image_base64"]))
    record[name]=dict(ms=result["render_duration_ms"],**result["stats"])
    (root/"isolation.json").write_text(json.dumps(report,indent=2))
    print(engine,name,[round(row["mean_luma"],4) for row in record[name]["rois"]],flush=True)

report={}
with tempfile.TemporaryDirectory() as temp:
    ctx=BridgeContext(project_root=temp,temp_dir=temp)
    for engine in ("CYCLES","BLENDER_EEVEE"):
        record=report[engine]={}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s=bpy.context.scene
        s.render.engine=engine
        s.cycles.seed=42
        s.world=bpy.data.worlds.new("World")
        s.world.node_tree.nodes.get("Background").inputs[1].default_value=.08
        call("create_or_update_camera",camera_name="Cam",location=[0,-6,0],rotation_euler=[math.pi/2,0,0],lens_mm=50)
        bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,0))
        cube=bpy.context.object
        m=bpy.data.materials.new("Neutral")
        cube.data.materials.append(m)
        shader=m.node_tree.nodes.get("Principled BSDF")
        bpy.ops.mesh.primitive_plane_add(size=12,location=(0,1,0),rotation=(math.pi/2,0,0))
        wall=bpy.context.object
        call("create_light",name="Area",light_type="area",energy=100,location=[0,-3,0],rotation_euler=[math.pi/2,0,0],size=2)
        s.cycles.max_bounces=0
        shoot("direct")
        change(L,"set_linking",light="Area",receivers=[cube.name])
        shoot("direct_link")
        change(L,"clear_linking",light="Area")
        s.cycles.max_bounces=8
        call("update_light",name="Area",energy=0)
        wall.hide_render=True
        shader.inputs["Metallic"].default_value=1
        shader.inputs["Roughness"].default_value=.06
        change(L,"shaper_create",name="Panel",kind="softbox_panel",location=[0,-3,0],
               rotation_euler=[math.pi/2,0,0],size=[1.6,1.6,.01],visible_to_camera=False,intensity=4)
        shoot("mirror")
        if engine=="BLENDER_EEVEE":
            # EEVEE screen traces cannot see an off-camera panel behind the camera-facing surface.
            call("update_light",name="Area",energy=25,diffuse_factor=0,volume_factor=0,
                 area_shape="RECTANGLE",size=1.6,size_y=1.6,cast_shadow=False)
            shoot("mirror_area")
            call("update_light",name="Area",energy=0)
        change(L,"shaper_remove",name="Panel")
        cube.scale=(.35,.35,.35)
        shader.inputs["Emission Color"].default_value=(1,1,1,1)
        shader.inputs["Emission Strength"].default_value=12
        shoot("lamp")
        change(C,"set_bloom",type="bloom",strength=1.5,threshold=1,size=.75,quality="high")
        shoot("bloom")
        change(C,"set_bloom",type="bloom",strength=.08,threshold=1,size=.38,quality="high")
        shoot("subtle")
        change(C,"remove")
        cube.hide_render=True
        call("create_light",name="Shaft",light_type="spot",location=[0,0,1.8],energy=1500,spot_size=.40)
        change("manage_atmosphere","light_shafts",name="Fog",light="Shaft",density=.4,size=[2,2,3.6])
        shoot("beam")
        change("manage_atmosphere","local_fog_remove",name="Fog")
