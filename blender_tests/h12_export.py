"""H12 end-to-end, isolated Blender and a temporary project."""
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4

import bpy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import exports
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import object_revision

scratch = tempfile.TemporaryDirectory()
root = Path(scratch.name).resolve()
ctx = BridgeContext(project_root=str(root), temp_dir=str(root))
s = bpy.context.scene
cube = s.objects["Cube"]
s.camera.location = (0,0,10)
s.camera.rotation_euler = (0,0,0)
s.camera.data.type = "ORTHO"
s.camera.data.ortho_scale = 6
s.render.fps = 24
s.cycles.use_denoising = False
s.view_settings.view_transform = "Standard"
bpy.ops.wm.save_as_mainfile(filepath=str(root/"fixture.blend"))
texture = bpy.data.images.new("red",width=8,height=8)
texture.generated_color = (.8,.01,.01,1)
texture.filepath_raw = "//red.png"
texture.save()
im = bpy.data.images.load("//red.png",check_existing=False)
mat = bpy.data.materials.new("Red")
mat.use_nodes = True
tree = mat.node_tree
tex = tree.nodes.new("ShaderNodeTexImage")
tex.image = im
emit = tree.nodes.new("ShaderNodeEmission")
tree.links.new(tex.outputs[0],emit.inputs[0])
tree.links.new(emit.outputs[0],tree.nodes.get("Material Output").inputs[0])
cube.data.materials.clear()
cube.data.materials.append(mat)


def call(op,**kw):
    return dispatch(op,kw,ctx)


def start(name,fmt="png",**kw):
    args = dict(name=name,format=fmt,width=128,height=128,engine="CYCLES",samples=1,
                frame_start=1,frame_end=2,operation_id=uuid4().hex,expected_session_id=str(uuid4()))
    args.update(kw)
    before = (s.frame_current,bpy.data.filepath,bpy.data.is_dirty,s.render.resolution_x)
    result = call("start_export",**args)
    assert before==(s.frame_current,bpy.data.filepath,bpy.data.is_dirty,s.render.resolution_x)
    return result


def wait(name):
    folder = root/"exports"/name
    exports.PROCESSES[folder].wait(timeout=240)
    p = call("get_export",name=name)
    print(name,p,flush=True)
    assert p["state"]=="done" and p["done"]==p["total"],p
    return folder


def reject(fn):
    try:
        fn()
    except BridgeError:
        return
    raise AssertionError("Expected rejection")


def pixels(path,size=(128,128)):
    img = bpy.data.images.load(str(path),check_existing=False)
    assert tuple(img.size)==size,tuple(img.size)
    data = img.pixels[:]
    bpy.data.images.remove(img)
    return data


def center(path):
    data = pixels(path)
    assert data[3]==0
    xs = [i%128 for i,a in enumerate(data[3::4]) if a>.9]
    return (min(xs)+max(xs)+1)/2 if xs else None


def channel(target,key,*pairs):
    return dict(type="set_channel",target=target,channel=key,keys=[
        dict(frame=f,value=v,ease="constant" if key=="visible" else "linear") for f,v in pairs])


def mechanism():
    ops = [dict(type="create_carrier",name=n,location=[0,0,0]) for n in ("A","B","C","D")]
    ops += [dict(type="attach",object=dict(name="Cube",expected_object_revision=object_revision(cube)),carrier="C"),
            channel("A","location.x",(1,0),(24,1.5)),
            dict(type="couple",target="B",source="A",channel="location.x",source_channel="location.x",factor=1.,offset=0.),
            dict(type="handover",carrier="C",to="B",frame=2),
            dict(type="handover",carrier="C",to="D",frame=20),
            channel("C","visible",(1,0),(3,1),(22,0))]
    call("edit_animation",operation_id="h12",expected_session_id=str(uuid4()),
         expected_animation_revision=call("get_animation")["animation_revision"],ops=ops)


def images():
    reject(lambda:start("../bad"))
    reject(lambda:start("odd","mp4",width=129))
    for fmt in ("mp4","jpeg"):
        reject(lambda:start("alpha",fmt,transparent_background=True))
    reject(lambda:dispatch("start_export",dict(name="x",format="png",operation_id="x",
        expected_session_id=str(uuid4())),BridgeContext()))
    reject(lambda:start("bad",exclude_objects=["missing"]))
    reject(lambda:start("huge",frame_end=7201))
    reject(lambda:start("tiny",height=63))
    reject(lambda:start("samples",samples=4097))
    im.filepath = "//missing.png"
    reject(lambda:start("missing"))
    im.filepath = "//red.png"
    assert start("check",validate_only=True)["valid"] and not (root/"exports").exists()
    for name in ("cancel","crash"):
        start(name,frame_end=24,transparent_background=True)
        reject(lambda:start("other"))
        folder = root/"exports"/name
        first = folder/(name+"_0001.png")
        deadline = time.time()+60
        while not first.exists() and time.time()<deadline and exports.PROCESSES[folder].poll() is None:
            time.sleep(.025)
        stamp = first.stat().st_mtime_ns
        live = call("get_export",name=name)
        assert live["state"]=="running" and live["keep_awake"] in ("active","unavailable")
        if name=="cancel":
            call("set_world",color=[.12,.12,.12])
            assert call("cancel_export",name=name)["state"]=="canceled"
        else:
            proc = exports.PROCESSES.pop(folder)
            assert call("get_export",name=name)["state"]=="running"
            proc.kill()
            proc.wait()
            assert call("get_export",name=name)["state"]=="interrupted"
        reject(lambda:start(name))
        reject(lambda:start(name,resume=True,width=256))
        start(name,resume=True,frame_end=24,transparent_background=True)
        wait(name)
        assert first.stat().st_mtime_ns==stamp
        assert len(list(folder.glob("*.png")))==24
        assert call("get_export",name=name,preview_frame=1)["image_base64"]
        data = pixels(first)
        i = 4*(64*128+64)
        assert data[3]==0 and data[i+3]==1 and data[i]>.5 and data[i+1]<.05,data[i:i+4]
    for w,h in ((1080,1920),(1920,1080),(1080,1350)):
        for fmt in ("jpeg","png","mp4"):
            name = fmt+str(h)
            options = {"transparent_background":True} if fmt=="png" else {}
            start(name,fmt,width=w,height=h,frame_end=1 if fmt=="jpeg" else 2,**options)
            folder = wait(name)
            image = bpy.data.images.load(str(folder/(name+("_0001.jpg" if fmt=="jpeg" else "_0001.png"))))
            assert tuple(image.size)==(w,h)
            if fmt=="png":
                assert image.pixels[3]==0
            if fmt=="mp4":
                strip = s.sequence_editor_create().strips.new_movie("movie",str(folder/(name+".mp4")),1,1)
                assert (strip.elements[0].orig_width,strip.elements[0].orig_height)==(w,h)
                assert strip.frame_duration==2
                s.sequence_editor_clear()
            bpy.data.images.remove(image)
    start("movie","mp4",frame_end=5,fps=50)
    folder = wait("movie")
    strip = s.sequence_editor_create().strips.new_movie("movie",str(folder/"movie.mp4"),1,1)
    assert strip.frame_duration==9 and abs(strip.fps-50)<.001
    s.render.resolution_x = s.render.resolution_y = 128
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.filepath = str(root/"decoded.png")
    bpy.ops.render.render(write_still=True)
    s.sequence_editor_clear()
    i = 4*(64*128+64)
    def rgb(path):
        return [round(255*(1.055*v**(1/2.4)-.055 if v>.0031308 else v*12.92)) for v in pixels(path)[i:i+3]]
    colors = rgb(root/"decoded.png"),rgb(folder/"movie_0001.png")
    print("MP4 vs PNG",colors,flush=True)
    assert max(abs(x-y) for x,y in zip(*colors))<=3
    mechanism()
    start("motion",frame_end=24,transparent_background=True)
    folder = wait("motion")
    frames = call("evaluate_animation",expected_animation_revision=call("get_animation")["animation_revision"],
                  frames=list(range(1,25)),objects=["Cube"])["frames"]
    for row in frames:
        o = row["objects"]["Cube"]
        x = center(folder/f"motion_{row['frame']:04d}.png")
        assert (abs(x-64-o["world_location"][0]*128/6)<1.5 if o["visible"] else x is None),(row,x)
    start("rate",frame_start=3,frame_end=9,fps=50,transparent_background=True)
    folder = wait("rate")
    xs = [center(path) for path in sorted(folder.glob("*.png"))]
    assert len(xs)==13 and xs==sorted(xs) and xs[-1]-xs[0]>6,xs


if __name__=="__main__":
    images()
    scratch.cleanup()
