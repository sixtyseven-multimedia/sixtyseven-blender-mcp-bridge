"""Integration checks with factory startup in background mode."""
import sys, bpy, warnings, tempfile, json
from pathlib import Path
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path('blender_addon').resolve()))
from blender_chatgpt_bridge.dispatcher import BridgeContext, OPERATIONS, validate_operation_args
warnings.simplefilter('error', DeprecationWarning)
def run(op,**args):
    with tempfile.TemporaryDirectory() as root:
        return OPERATIONS[op][0](validate_operation_args(op,args),BridgeContext(project_root=root,temp_dir=root))
d=bpy.data
r=run('create_light',name='Test',light_type='area',temperature_k=4100,area_shape='RECTANGLE',size_y=3,spread_deg=90,cycles_mis=True)
assert r['light']['temperature_k']==4100
assert run('create_or_update_camera',camera_name='Camera',dof_enabled=True,dof_focus_object='Cube',dof_blades=6)['dof']['dof_enabled']
cube=d.objects['Cube']
names=[]
for i,kind in enumerate(['SUBSURF','BEVEL','BOOLEAN','ARRAY']):
    o=cube.copy()
    bpy.context.scene.collection.objects.link(o)
    names.append(o.name)
    o.location.x=3*i
    m=o.modifiers.new(kind,kind)
    if kind=='BOOLEAN':
        m.object=cube
        o.location.x=.8
        o.location.y=1
    if kind=='ARRAY':m.count=4
bpy.context.view_layer.update()
def state():
    return [[x.name for x in group] for group in (d.objects,d.meshes,d.cameras,d.scenes,d.worlds,d.materials)]+[[len(o.modifiers) for o in d.objects]]
before=state()
import numpy as np, base64
pictures=[]
for enabled in (False,True):
    result=run('render_preview',view_mode='solid',view='iso',focus_names=names,width=768,height=768,samples=1,evaluate_modifiers=enabled)
    assert result['evaluation_mode'] == ('viewport' if enabled else 'base_mesh')
    assert result['modifier_count']==4*enabled
    assert state()==before
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'preview.png'
        path.write_bytes(base64.b64decode(result['image_base64']))
        image=d.images.load(str(path))
        pictures.append(np.array(image.pixels[:]).reshape(768,768,4))
        d.images.remove(image)
delta=np.mean(np.max(abs(pictures[1]-pictures[0]),axis=2)>.05)
print('Changed pixels',delta)
assert delta>.03

from uuid import uuid4
def change(op,action,**kw):
    before=run(op,action="get")
    return run(op,action=action,expected_revision=before["revision"],expected_session_id=str(uuid4()),operation_id=uuid4().hex,**kw)
L="manage_lighting"
change(L,"rig_create",name="Studio",targets=["Cube"],rig="three_point",validate_only=True)
assert "H10/Studio" not in d.collections
change(L,"rig_create",name="Studio",targets=["Cube"],rig="three_point")
change(L,"rig_update",name="Studio",intensity=2)
change(L,"set_linking",light="Studio.1",receivers=["Cube"])
change(L,"clear_linking",light="Studio.1")
token=change(L,"set_ray_visibility",targets=["Cube"],camera=False)["restore_token"]
assert not cube.visible_camera
change(L,"restore_ray_visibility",restore_token=token)
assert cube.visible_camera
change(L,"rig_remove",name="Studio")
change(L,"shaper_create",kind="reflector",name="Card")
change(L,"shaper_remove",name="Card")
assert state()==before
change(L,"shaper_create",kind="gobo_flag",name="Gobo")
assert len(d.objects["Gobo"].data.polygons)==5
change(L,"shaper_remove",name="Gobo")
assert state()==before
print("Lighting OK")

A="manage_atmosphere"
C="configure_compositor"
origin=bpy.context.scene.world
change(A,"set_sky",add_sun_light=True)
change(A,"set_haze",force=True)
change(A,"remove")
assert bpy.context.scene.world==origin
change(A,"local_fog_create",name="Mist",falloff="radial")
change(A,"local_fog_update",name="Mist",falloff="noise")
change(A,"local_fog_remove",name="Mist")
change(C,"set_bloom")
change(C,"set_bloom",type="fog_glow")
change(C,"remove")
assert state()==before
print("Atmosphere and compositor OK")
result=run("import_svg",name="Inline",svg_content='<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm" viewBox="0 0 10 10"><path d="M1 1L9 1L9 9L1 9Z"/></svg>')
assert result["source"]=="inline"

s=bpy.context.scene
s.eevee.taa_render_samples=2
old=bpy.context.view_layer.material_override
change(C,"set_bloom",enable_for_render=False,enable_for_preview=True)
for engine in ("BLENDER_EEVEE","CYCLES"):
    s.render.engine=engine
    r=run("render_preview",view_mode="lighting",width=256,height=256,samples=2,stats=True,
          rois=[dict(x0=.25,y0=.25,x1=.75,y1=.75,sharpness=True)])
    assert r["stats"]["rois"][0]["sharpness"]>=0
    assert bpy.context.view_layer.material_override==old and not s.compositor_effects[-1].enable_for_render
    print(engine,r["stats"]["mean_luma"])
change(C,"remove")
