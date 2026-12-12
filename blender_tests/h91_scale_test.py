"""One metre panels, two repeats horizontally and four vertically, on both mapping routes."""
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

import bpy
import numpy as np
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.revision import mesh_revision

tmp=tempfile.TemporaryDirectory()
root=Path(tmp.name)
context=BridgeContext(str(root), tmp.name)
output=Path(sys.argv[sys.argv.index("--")+1]) if "--" in sys.argv else root
output=output.resolve()
output.mkdir(exist_ok=True)
def ids():
    return dict(operation_id=str(uuid4()),expected_session_id=str(uuid4()))

def call(op,**args):
    return dispatch(op,args,context)

(root/"textures").mkdir()
tile=bpy.data.images.new("Calibration",width=128,height=128)
y,x=np.indices((128,128))
pixels=np.ones((128,128,4),dtype=np.float32)
pixels[:,:,:3]=np.where((x<12)|(y<12),.05,.95)[:,:,None]
tile.pixels.foreach_set(pixels.ravel())
tile.file_format="PNG"
tile.filepath_raw=str(root/"textures/grid_diff.png")
tile.save()
bpy.data.images.remove(tile)
scene=bpy.context.scene
cube=bpy.data.objects["Cube"]
cube.data.materials.clear()
for vertex in cube.data.vertices:
    vertex.co *= .5
cube.data.update()
for i,route in enumerate(("uv","box")):
    panel=cube if not i else cube.copy()
    if i:
        panel.data=cube.data.copy()
        scene.collection.objects.link(panel)
    panel.name=route
    panel.location.x=i*1.1-.55
    if not i:
        call("manage_uv",action="project",object_name=panel.name,axis="y",method="planar",rotation_degrees=90,
             scale=[4,2],expected_mesh_revision=mesh_revision(panel.data),**ids())
    call("material_library",action="from_texture_set",set_key="textures/grid",mapping=route,
         object_name=panel.name,name=route,real_size_m=[.5,.25],validate_only=False,**ids())
    call("assign_material",object_name=panel.name,material_name=route,replace_existing=True)
    # Isolate coordinate mapping from illumination in this measurement.
    tree=bpy.data.materials[route].node_tree
    tree.links.new(tree.nodes["Map color"].outputs["Color"],tree.nodes["Material Output"].inputs["Surface"])
scene.camera.location=(0,-5,0)
scene.camera.rotation_euler=(np.pi/2,0,0)
scene.camera.data.type="ORTHO"
scene.camera.data.ortho_scale=2.4
scene.render.engine="CYCLES"
scene.cycles.samples=2
scene.cycles.use_denoising=False
scene.render.resolution_x=960
scene.render.resolution_y=480
scene.render.resolution_percentage=100
scene.render.filepath=str(output/"scale.png")
scene.render.image_settings.file_format="PNG"
bpy.ops.render.render(write_still=True)
image=bpy.data.images.load(scene.render.filepath)
rgb=np.array(image.pixels[:]).reshape(480,960,4)[:,:,0]
def period(line,expected):
    starts=np.flatnonzero(np.diff((line>.25).astype(int),prepend=0)==1)
    assert len(starts)>1 and np.max(np.abs(np.diff(starts)-expected))<4,starts
for centre in (260,700):
    period(rgb[275,centre-200:centre+200],200)
    period(rgb[40:440,centre+50],100)
print("PASS H9.1 metric pitch")
