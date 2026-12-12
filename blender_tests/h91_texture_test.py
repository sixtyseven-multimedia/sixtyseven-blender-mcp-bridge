"""Run in isolated factory Blender, optionally with an external texture fixture."""
from pathlib import Path
import sys
import tempfile
from uuid import uuid4
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
context = BridgeContext(str(root), tmp.name)
def call(op, **args):
    return dispatch(op,args,context)

def ids():
    return dict(operation_id=str(uuid4()),expected_session_id=str(uuid4()))

def reject(code, op, **args):
    try:
        call(op, **args)
    except BridgeError as error:
        assert error.code == code and tmp.name not in str(error), (error.code, error)
        return error
    raise AssertionError(code)

def counts():
    return len(bpy.data.materials),len(bpy.data.images)

reject("TEXTURE_DIR_MISSING","manage_images",action="import_file",relative_path="textures/x.png")
folder=root/"textures"
folder.mkdir()
reject("FILE_NOT_FOUND","manage_images",action="import_file",relative_path="textures/x.png")
reject("PATH_OUTSIDE_PROJECT_ROOT","manage_images",action="scan",relative_path="../bad")
image=bpy.data.images.new("checker",width=64,height=64)
image.generated_type="UV_GRID"
image.file_format="PNG"
image.filepath_raw=str(folder/"test_diff.png")
image.save()
bpy.data.images.remove(image)
payload=(folder/"test_diff.png").read_bytes()
for suffix in ("rough","nor_gl","disp","ao","nor_dx","nor","orm","albedo"):
    (folder/f"test_{suffix}.png").write_bytes(payload)
# Saved definition versus a later manual color import under the original data-map name.
oak = folder/"oak_rough.png"
oak.write_bytes(payload)
oak_plan = call("material_library", action="from_texture_set", set_key="textures/oak",
                mapping="uv", real_size_m=[1,1], name="Oak")
import json
call("material_library", action="save", definition=json.dumps(oak_plan["definition"]), **ids())
call("manage_images", action="import_file", relative_path="textures/oak_rough.png")
baseline = counts()
for action in ("validate", "instantiate"):
    extra = dict(material_name="OakCopy", **ids()) if action=="instantiate" else {}
    error = reject("TARGET_ALREADY_EXISTS", "material_library", action=action, definition_name="oak", **extra)
    assert error.details["image_name"] == oak.name and error.details["expected_role"] == "data"
    assert counts()==baseline and bpy.data.images[oak.name].colorspace_settings.name=="sRGB"
oak.write_bytes(payload+b"changed")
reject("TEXTURE_CHANGED", "material_library", action="validate", definition_name="oak")
oak.write_bytes(payload)
bpy.data.images[oak.name].name = "Manual Oak"
assert call("material_library", action="validate", definition_name="oak")["valid"]
assert counts()==baseline
call("material_library", action="instantiate", definition_name="oak", material_name="OakCopy", **ids())
assert bpy.data.images[oak.name].colorspace_settings.name=="Non-Color"

args=dict(action="from_texture_set",set_key="textures/test",mapping="uv",real_size_m=[.5,.25],name="Wood",object_name="Cube")
reject("AMBIGUOUS_TEXTURE_SET","material_library",**args)
(folder/"test_albedo.png").unlink()
cube=bpy.data.objects["Cube"]
while cube.data.uv_layers:
    cube.data.uv_layers.remove(cube.data.uv_layers[0])
call("manage_images", action="import_file", relative_path="textures/test_rough.png")
before=counts()
plan=call("material_library",**args)
assert counts()==before
assert {"UV_MISSING","NORMAL_DIRECTX","NORMAL_CONVENTION_UNKNOWN","HEIGHT_DISABLED","PACKED_UNUSED"} <= set(plan["warnings"])
rough = next(i["image_name"] for i in plan["imports"] if i["target"]=="Roughness")
assert rough != "test_rough.png"
occupied = bpy.data.images.new(rough, width=1, height=1)
reject("TARGET_ALREADY_EXISTS", "material_library", **args)
bpy.data.images.remove(occupied)
apply=dict(args,validate_only=False,**ids())
from unittest.mock import patch
with patch("blender_chatgpt_bridge.operations.material_library.apply_definition",
           side_effect=BridgeError("VALIDATION_ERROR","Injected graph failure")):
    reject("VALIDATION_ERROR","material_library",**apply)
assert counts()==before
result=call("material_library",**apply)
assert result["imports"]==plan["imports"]
assert bpy.data.images[rough].colorspace_settings.name=="Non-Color"
assert bpy.data.images["test_rough.png"].colorspace_settings.name=="sRGB"
reject("TARGET_ALREADY_EXISTS","material_library",**args)
names = {rough}
for version in (2,3):
    (folder/"test_rough.png").write_bytes(payload+bytes([version]))
    changed = call("material_library",**dict(apply,name=f"Wood{version}",**ids()))
    names.add(next(i["image_name"] for i in changed["imports"] if i["target"]=="Roughness"))
assert len(names)==3
(folder/"test_rough.png").write_bytes(payload)
assert "UV_MISSING" in call("assign_material",object_name="Cube",material_name="Wood")["warnings"]
doc=json.dumps(plan["definition"])
call("material_library",action="save",definition=doc,**ids())
for mat in list(bpy.data.materials):
    if mat.name=="Wood": bpy.data.materials.remove(mat)
for im in list(bpy.data.images):
    if im.name.startswith("test_") or im.name in names: bpy.data.images.remove(im)
call("manage_images",action="import_file",relative_path="textures/test_diff.png",image_name="Alias")
before=counts()
(folder/"test_rough.png").write_bytes(payload+b"changed")
reject("TEXTURE_CHANGED","material_library",action="instantiate",definition_name="wood",material_name="Replay",**ids())
assert counts()==before
(folder/"test_rough.png").write_bytes(payload)
call("material_library",action="instantiate",definition_name="wood",material_name="Replay",**ids())
box=call("material_library",**dict(apply,name="Box",mapping="box",height="bump"))
assert "BOX_NORMAL_UNUSED" in box["warnings"]
assert tuple(bpy.data.materials["Box"].node_tree.nodes["Scale"].inputs["Scale"].default_value)==(2,2,4)
for language in ("en_US","de_DE"):
    prefs=bpy.context.preferences.view
    prefs.language=language
    prefs.use_translate_interface=True
    prefs.use_translate_new_dataname=True
    for checker in (False,True):
        preview=call("render_preview",view_mode="material",material_names=["Replay"],width=128,height=128,
                     samples=2,uv_test=checker,background="checker" if checker else "neutral_gray",engine="cycles")
        assert preview["byte_size"]>100
    print("PASS material preview",language)
prefs.language="en_US"
if "--" in sys.argv and sys.argv.index("--")+1<len(sys.argv):
    context.project_root=sys.argv[sys.argv.index("--")+1]
    files=call("manage_images",action="scan")["files"]
    assert len(files)==4 and len({f["set_key"] for f in files})==1
    cherry=call("material_library",**dict(apply,name="Cherry",set_key=files[0]["set_key"]))
    print("Cherry",cherry["total_bytes"],[(x["width"],x["height"],x["target"]) for x in cherry["imports"]])
    from blender_chatgpt_bridge.revision import mesh_revision
    cube.data.uv_layers.new(name="Grain")
    scene=bpy.context.scene
    for v in cube.data.vertices:
        v.co *= .5
    for i in range(2):
        panel=cube if not i else cube.copy()
        if i:
            panel.data=cube.data.copy()
            scene.collection.objects.link(panel)
        panel.location.x=i*1.04-.52
        call("manage_uv",action="project",object_name=panel.name,axis="y",method="planar",rotation_degrees=90,
             scale=[4,2],expected_mesh_revision=mesh_revision(panel.data),**ids())
        call("assign_material",object_name=panel.name,material_name="Cherry",replace_existing=True)
    scene.camera.location=(0,-5,0)
    scene.camera.rotation_euler=(1.57079632679,0,0)
    scene.camera.data.type="ORTHO"
    scene.camera.data.ortho_scale=2.2
    scene.render.engine="CYCLES"
    scene.cycles.samples=6
    scene.render.resolution_x=960
    scene.render.resolution_y=480
    scene.render.resolution_percentage=100
    light=bpy.data.objects["Light"]
    light.location=(0,-3,3)
    light.data.energy=2400
    scene.view_settings.exposure=2.2
    light.data.shadow_soft_size=2
    out=Path(sys.argv[sys.argv.index("--")+2]) if sys.argv.index("--")+2<len(sys.argv) else root
    scene.render.filepath=str((out/"cherry.png").resolve())
    scene.render.image_settings.file_format="PNG"
    bpy.ops.render.render(write_still=True)
    findings=call("analyze_material",target_name="Cherry")["findings"]
    print("analysis",findings)
    assert not any(f.get("severity")=="error" for f in findings)
print("PASS H9.1 textures")
