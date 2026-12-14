"""Measure recovered colors in linear RGB at interior points on both shared meshes."""
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4

import bpy
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import exports

scratch = tempfile.TemporaryDirectory()
root = Path(scratch.name).resolve()
ctx = BridgeContext(project_root=str(root))
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
bpy.ops.mesh.primitive_plane_add(size=.8,location=(-.5,0,0))
left = bpy.context.object
left.name = "Left"
left.data.uv_layers.remove(left.data.uv_layers.active)
right = left.copy()
right.location.x = .5
right.name = "Right"
s.collection.objects.link(right)
mat = bpy.data.materials.new("World gradient")
mat.use_nodes = True
left.data.materials.append(mat)
tree = mat.node_tree
shader = tree.nodes.get("Principled BSDF")
shader.inputs["Emission Strength"].default_value = 1
geometry = tree.nodes.new("ShaderNodeNewGeometry")
split = tree.nodes.new("ShaderNodeSeparateXYZ")
tree.links.new(geometry.outputs["Position"],split.inputs[0])
for axis,channel in enumerate(["Base Color","Emission Color"]):
    math = tree.nodes.new("ShaderNodeMath")
    math.operation = "MULTIPLY_ADD"
    math.inputs[1].default_value = .5
    math.inputs[2].default_value = .5
    tree.links.new(split.outputs[axis],math.inputs[0])
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (.1,.8,.25,1)
    ramp.color_ramp.elements[1].color = (.9,.2,.55,1)
    tree.links.new(math.outputs[0],ramp.inputs[0])
    tree.links.new(ramp.outputs[0],shader.inputs[channel])


def run(name,profile,**extra):
    dispatch("start_export",dict(name=name,format="glb",operation_id=uuid4().hex,
             expected_session_id=str(uuid4()),profile=profile,texture_max_size=256,**extra),ctx)
    folder = root/"exports"/name
    proc = exports.PROCESSES[folder]
    if name=="stop":
        until = time.monotonic()+60
        while proc.poll() is None and time.monotonic()<until:
            p = exports.status(folder)
            if p.get("stage")=="baking":
                assert p["keep_awake"] in ("active","unavailable")
                result = dispatch("cancel_export",dict(name=name),ctx)
                assert result["state"]=="canceled"
                assert not (folder/"stop.glb").exists()
                return
            time.sleep(.005)
        raise AssertionError("Missing baking stage")
    proc.wait(timeout=180)
    p = exports.status(folder)
    print(name,p,flush=True)
    assert p["state"]=="done",p
    assert len(p["report"].get("baked",[]))==(0 if name=="off" else 4)
    return folder/(name+".glb")


run("stop","web")
run("off","full",bake_materials=False)
paths = [run(profile,profile) for profile in ("web","full")]
assert left.data==right.data and not left.data.uv_layers and left.active_material==right.active_material
assert not any(n.type=="TEX_IMAGE" for n in tree.nodes)
for path in paths:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    errors = []
    for name in ("Left","Right"):
        o = bpy.data.objects[name]
        mesh = o.data
        bsdf = next(n for n in o.active_material.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
        for axis,key in enumerate(("Base Color","Emission Color")):
            texture = bsdf.inputs[key].links[0].from_node
            assert texture.type=="TEX_IMAGE"
            image = texture.image
            w,h = image.size
            print("texture",key,image.name,image.colorspace_settings.name,image.is_float,flush=True)
            assert max(w,h)<=256
            for tri in mesh.loop_triangles:
                uv = sum((mesh.uv_layers.active.data[i].uv for i in tri.loops),Vector((0,0)))/3
                p = o.matrix_world @ tri.center
                t = .5+.5*p[axis]
                expected = (.1+.8*t,.8-.6*t,.25+.3*t)
                i = 4*(int(uv.y*h)*w+int(uv.x*w))
                actual = image.pixels[i:i+3]
                if image.colorspace_settings.name=="sRGB" and not image.is_float:
                    actual = tuple(((v+.055)/1.055)**2.4 if v>.04045 else v/12.92 for v in actual)
                errors.append(max(abs(a-b) for a,b in zip(actual,expected)))
                assert errors[-1]<.04,(key,name,p[:],actual,expected)
    print("PASS",path.stem,"linear RGB samples",len(errors),"max error",max(errors),flush=True)
scratch.cleanup()
