"""Workbench QA on disposable meshes, independent of the active Blender instance."""
import base64
from pathlib import Path
import tempfile
import sys
import bpy
from unittest.mock import patch

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations.preview_views import modeling_scene
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision

tmp=tempfile.TemporaryDirectory()
context=BridgeContext(temp_dir=tmp.name)
destination=Path(sys.argv[sys.argv.index("--")+1]) if "--" in sys.argv else Path(tmp.name)
destination.mkdir(exist_ok=True)
cube=bpy.data.objects["Cube"]
mod=cube.modifiers.new("Wall","SOLIDIFY")
mod.thickness=.2
mod.use_even_offset=True
bpy.context.view_layer.update()
section=dict(axis="y",offset=0,keep="positive")

def snapshot():
    return ([len(getattr(bpy.data,k)) for k in ("objects","meshes","cameras","scenes","worlds","materials","images")],
            [(o.name,mesh_revision(o.data),list(o.matrix_world.translation)) for o in bpy.context.scene.objects if o.type=="MESH"])

def render(name,**args):
    before=snapshot()
    try:
        result=dispatch("render_preview",dict(width=512,height=384,view_mode="matcap",samples=4,**args),context)
        (destination/(name+".jpg")).write_bytes(base64.b64decode(result["image_base64"]))
        return result
    finally:
        assert snapshot()==before,(before,snapshot())

with modeling_scene(bpy,"solid","front",["Cube"],1,True,{},dict(section=section)) as (scene,_):
    caps=[o for o in scene.objects if o.name.startswith("Section cap")]
    area=sum(p.area for o in caps for p in o.data.polygons)
    assert abs(area-(4-1.6**2)) < .001, area
default = render("default",view="front")
explicit = render("explicit",view="front",matcap="clay",cavity=False)
def decoded(name):
    image=bpy.data.images.load(str((destination/(name+".jpg")).resolve()),check_existing=False)
    try:
        return image.pixels[:]
    finally:
        bpy.data.images.remove(image)
assert decoded("default")==decoded("explicit")
import numpy as np
for label, opts in [("single", dict(view="front")), ("pair", dict(views=["front", "top"]))]:
    result = dispatch("render_preview", dict(width=256 if label=="single" else 512, height=256,
                      view_mode="solid", samples=4, format="png", **opts), context)
    (destination/(label+".png")).write_bytes(base64.b64decode(result["image_base64"]))
    loaded = bpy.data.images.load(str((destination/(label+".png")).resolve()), check_existing=False)
    try:
        cell = np.array(loaded.pixels[:]).reshape(256,-1,4)[:,:256,:3]
        if label == "single":
            reference = cell
        else:
            np.testing.assert_array_equal(cell, reference)
    finally:
        bpy.data.images.remove(loaded)
render("section",section=section,view="front",matcap="clay")
bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=32,location=(3,0,0))
sphere=bpy.context.object
for f in sphere.data.polygons:
    f.use_smooth=True
smooth = render("smooth",matcap="stripes_h",frame_names=[sphere.name],cavity=True,
                view="custom",azimuth_deg=20,elevation_deg=12)
for v in sphere.data.vertices:
    if v.co.z>0:
        v.co.x+=.45*v.co.z
sphere.data.update()
bpy.context.view_layer.update()
for cap in ("clay","stripes_h","stripes_v","normals"):
    probe=render(cap,matcap=cap,frame_names=[sphere.name],cavity=True,view="custom",azimuth_deg=20,elevation_deg=12)
    if cap == "stripes_h":
        assert decoded("smooth") != decoded("stripes_h")
result=render("sheet",views=["front","custom","iso","top"],azimuth_deg=-30,elevation_deg=14,section=section,max_bytes=262144)
assert len(result["cells"])==4 and result["byte_size"]<=262144
bpy.ops.mesh.primitive_plane_add()
plane=bpy.context.object
result=render("open",section=section,focus_names=[plane.name],view="iso")
assert "SECTION_UNCAPPED" in result["warnings"]
with patch("blender_chatgpt_bridge.operations.render.budgets.check",side_effect=BridgeError("OPERATION_ABORTED","cancelled")):
    try:
        render("cancel",section=section)
    except BridgeError as error:
        assert error.code=="OPERATION_ABORTED"
    else:
        raise AssertionError("Cancellation ignored")
print("PASS H9.1 previews")
