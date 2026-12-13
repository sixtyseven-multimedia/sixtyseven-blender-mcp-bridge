"""Source vs GLB and decoded geometry, including skin and morph animation."""
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

import bpy
from mathutils.kdtree import KDTree

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import exports
from blender_chatgpt_bridge.protocol import BridgeError

scratch = tempfile.TemporaryDirectory()
root = Path(scratch.name).resolve()
ctx = BridgeContext(project_root=str(root))


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=False)
    s = bpy.context.scene
    s.frame_end = 12
    return s,s.objects["Cube"]


def run(name):
    dispatch("start_export",dict(name=name,format="glb",operation_id=uuid4().hex,
             expected_session_id=str(uuid4())),ctx)
    folder = root/"exports"/name
    exports.PROCESSES[folder].wait(timeout=180)
    result = dispatch("get_export",dict(name=name),ctx)
    assert result["state"]=="done",result
    report = result["report"]
    assert report["source_meshes"]==report["meshes"]==report["import_meshes"]==1
    assert report["source_triangles"]==report["triangles"]==report["import_triangles"]
    print(name,report,flush=True)
    return folder/(name+".glb"),report


def positions(frame):
    s = bpy.context.scene
    s.frame_set(frame)
    obj = next(o for o in s.objects if o.type=="MESH")
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]


def animation(name):
    samples = {f:positions(f) for f in range(1,13)}
    assert (samples[1][0]-samples[12][0]).length>.1 or (samples[1][-1]-samples[12][-1]).length>.1
    path,r = run(name)
    assert r["clips"]==1 and r["triangles"]==12
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path),disable_bone_shape=True)
    for frame,points in samples.items():
        decoded = positions(frame)
        kd = KDTree(len(decoded))
        for i,v in enumerate(decoded):
            kd.insert(v,i)
        kd.balance()
        error = max(kd.find(v)[2] for v in points)
        assert error<=.001,(name,frame,error)


s,cube = reset()
cube.shape_key_add(name="Basis")
key = cube.shape_key_add(name="Stretch")
for v in key.data:
    v.co.z *= 2
for f,value in ((1,0),(12,1)):
    key.value = value
    key.keyframe_insert("value",frame=f)
bevel = cube.modifiers.new("Edge","BEVEL")
try:
    run("invalid")
except BridgeError as exc:
    assert "Cube" in str(exc) and "Edge" in str(exc) and not (root/"exports"/"invalid").exists()
else:
    raise AssertionError("Shape key with bevel must be rejected")
cube.modifiers.remove(bevel)
animation("morph")

s,cube = reset()
bpy.ops.object.armature_add()
arm = bpy.context.object
cube.parent = arm
cube.modifiers.new("Skin","ARMATURE").object = arm
bone = arm.pose.bones[0]
cube.vertex_groups.new(name=bone.name).add(range(8),1,"REPLACE")
bone.rotation_mode = "XYZ"
for f,value in ((1,0),(12,1)):
    bone.rotation_euler.x = value
    bone.keyframe_insert("rotation_euler",frame=f)
animation("skin")

s,cube = reset()
group = bpy.data.node_groups.new("Instances","GeometryNodeTree")
for direction in ("INPUT","OUTPUT"):
    group.interface.new_socket(name="Geometry",in_out=direction,socket_type="NodeSocketGeometry")
line = group.nodes.new("GeometryNodeMeshLine")
line.inputs["Count"].default_value = 5
line.inputs["Offset"].default_value = (2,0,0)
node = group.nodes.new("GeometryNodeInstanceOnPoints")
group.links.new(line.outputs[0],node.inputs["Points"])
group.links.new(group.nodes.new("GeometryNodeMeshCube").outputs[0],node.inputs["Instance"])
group.links.new(node.outputs[0],group.nodes.new("NodeGroupOutput").inputs[0])
cube.modifiers.new("Array","NODES").node_group = group
volume = bpy.data.objects.new("Cloud",bpy.data.volumes.new("Cloud"))
s.collection.objects.link(volume)
bpy.ops.object.grease_pencil_add(type="MONKEY")
gp = bpy.context.object
_,report = run("instances")
assert report["triangles"]==60
for name in (gp.name,volume.name):
    assert any(name in note for note in report["simplifications"])
print("PASS: skin and morph vertex positions, instances, named losses and modifier validation")
scratch.cleanup()
