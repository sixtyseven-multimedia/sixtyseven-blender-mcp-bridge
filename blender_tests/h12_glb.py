"""GLB round-trip on the same isolated H11 mechanism as the image suite."""
from pathlib import Path
import sys
import json

import bpy

sys.path.insert(0,str(Path(__file__).parent))
from h12_export import call, channel, cube, ctx, exports, im, mechanism, reject, root, s, scratch, tree, uuid4


def run(name,**kw):
    args = dict(name=name,format="glb",operation_id=uuid4().hex,expected_session_id=str(uuid4()))
    args.update(kw)
    return call("start_export",**args)


def finish(name):
    folder = root/"exports"/name
    exports.PROCESSES[folder].wait(timeout=180)
    status = call("get_export",name=name)
    print(status,flush=True)
    assert status["state"]=="done",status
    report = json.loads((folder/"report.json").read_text())
    assert report["meshes"]==report["import_meshes"]==1
    assert report["triangles"]==report["import_triangles"]==12
    assert any("Red" in note for note in report["simplifications"])
    return folder/(name+".glb"),report


reject(lambda:run("../bad"))
reject(lambda:run("size",width=1024))
reject(lambda:run("no",animation=False,frame_end=3))
tree.nodes.new("ShaderNodeTexNoise")
run("static",profile="full")
static,report = finish("static")
assert not report["clips"]
reject(lambda:run("static"))
bpy.ops.object.text_add()
label = bpy.context.object
label.data.body = "GLB"
label.data.extrude = .05
bpy.ops.curve.primitive_bezier_curve_add()
curve = bpy.context.object
curve.data.bevel_depth = .03
run("forms",animation=False,exclude_objects=["Cube"],cameras=False,lights=False)
folder = root/"exports"/"forms"
exports.PROCESSES[folder].wait(timeout=120)
forms = call("get_export",name="forms")
print("forms",forms,flush=True)
assert forms["state"]=="done" and forms["report"]["meshes"]==2 and forms["report"]["objects"]==2
for o in (curve,label):
    bpy.data.objects.remove(o,do_unlink=True)
run("aborted",animation=False)
assert call("cancel_export",name="aborted")["state"]=="canceled"
run("aborted",animation=False,resume=True)
finish("aborted")
mechanism()
call("edit_animation",operation_id="h12more",expected_session_id=str(uuid4()),
     expected_animation_revision=call("get_animation")["animation_revision"],ops=[
        dict(type="create_carrier",name="Scale",location=[0,0,0]),
        channel("Scale","scale.x",(1,1),(24,2)),
        dict(type="look_at",camera=s.camera.name,target="C",up="Y")])
before = (root/"red.png").read_bytes()
im.scale(4096,1024)
im.pack()
run("clip",frame_start=1,frame_end=24)
clip,report = finish("clip")
assert report["clips"]==1 and len(report["checked_frames"])==24
assert (root/"red.png").read_bytes()==before and im.size[0]==4096
poses = []
for f in range(1,25):
    s.frame_set(f)
    poses.append((s.camera.matrix_world.to_quaternion(),s.objects["C"].matrix_world.translation.copy(),
                  cube.hide_render,s.objects["Scale"].scale.x))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(static))
assert all(abs(n-2)<.001 for n in bpy.data.objects["Cube"].dimensions)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(clip))
s = bpy.context.scene
assert max(max(i.size) for i in bpy.data.images if i.type=="IMAGE")==2048
for f,(q,xyz,hidden,scale) in enumerate(poses,1):
    s.frame_set(f)
    o = s.objects["Cube"]
    assert (o.matrix_world.translation-xyz).length<.001,(f,o.matrix_world.translation[:],xyz[:],hidden,s.render.fps)
    assert (max(o.scale)<.001)==hidden
    assert abs(s.objects["Scale"].scale.x-scale)<.001
    assert abs(q.dot(s.objects["Camera"].matrix_world.to_quaternion()))>.99999
s.frame_set(2,subframe=.95)
assert max(s.objects["Cube"].scale)<.001
print("PASS: GLB geometry, profiles, visibility, camera, scale and H11 transfers",flush=True)
scratch.cleanup()
