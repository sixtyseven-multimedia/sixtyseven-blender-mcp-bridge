"""Isolated Blender worker. Only fixed operations on a project snapshot."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from export_io import WORK, atomic, clean_work, frame_path, lock, mark_work, read


@contextmanager
def awake():
    release = None
    try:
        if sys.platform=="win32":
            import ctypes
            call = ctypes.windll.kernel32.SetThreadExecutionState
            if call(0x80000001):
                release = lambda: call(0x80000000)
        else:
            command = (["caffeinate","-i","-w",str(os.getpid())] if sys.platform=="darwin" else
                       ["systemd-inhibit","--what=sleep","--mode=block","cat"])
            proc = subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL)
            time.sleep(.1)
            if proc.poll() is None:
                release = proc.terminate
    except (OSError,AttributeError):
        pass
    try:
        yield "active" if release else "unavailable"
    finally:
        if release:
            release()


class Canceled(Exception):
    pass


def graphics_device():
    import gpu
    try:
        return gpu.platform.renderer_get() or "GPU (renderer unavailable)"
    except (SystemError,RuntimeError):
        return "GPU (renderer unavailable)"


def configure(scene,j):
    import bpy
    r = scene.render
    r.resolution_percentage = 100
    r.resolution_x,r.resolution_y = j["width"],j["height"]
    r.use_border = False
    r.use_multiview = False
    r.use_file_extension = True
    r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "JPEG" if j["format"]=="jpeg" else "PNG"
    r.image_settings.color_depth = "8"
    r.image_settings.quality = j["quality"]
    r.film_transparent = j.get("transparent_background",False)
    r.image_settings.color_mode = "RGBA" if r.film_transparent else "RGB"
    r.engine = j["engine"]
    scene.eevee.taa_render_samples = j["samples"]
    scene.cycles.samples = j["samples"]
    scene.cycles.device = "CPU"
    if r.engine=="CYCLES" and j["gpu"]!="NONE":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = j["gpu"]
            prefs.refresh_devices()
            devices = [d for d in prefs.devices if d.type==j["gpu"]]
            if devices:
                for d in prefs.devices:
                    d.use = d in devices
                scene.cycles.device = "GPU"
                return j["gpu"]
        except (KeyError,TypeError,RuntimeError):
            pass
    if r.engine!="CYCLES":
        # In background mode Blender may expose no Python GPU context.
        return graphics_device()
    return "CPU"


def preview(path,tmp,scene):
    import bpy
    image = bpy.data.images.load(str(path),check_existing=False)
    try:
        factor = min(1,512/max(image.size))
        image.scale(*(max(1,round(n*factor)) for n in image.size))
        image.save_render(str(tmp),scene=scene)
        os.replace(tmp,path.with_suffix(".preview"))
    finally:
        bpy.data.images.remove(image)


def encode(folder,tmp,j,update):
    import bpy
    video = bpy.data.scenes.new("H12 video")
    video.view_settings.view_transform = "Standard"
    r = video.render
    r.resolution_percentage = 100
    r.resolution_x,r.resolution_y = j["width"],j["height"]
    r.fps = max(1,round(j["fps"]))
    r.fps_base = r.fps/j["fps"]
    r.image_settings.media_type = "VIDEO"
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format = "MPEG4"
    r.ffmpeg.codec = "H264"
    quality = j["quality"]
    r.ffmpeg.constant_rate_factor = ("PERC_LOSSLESS" if quality>=90 else "HIGH" if quality>=65
                                     else "MEDIUM" if quality>=35 else "LOW")
    r.ffmpeg.audio_codec = "NONE"
    r.filepath = str(tmp/"video.mp4")
    video.frame_start,video.frame_end = 1,j["total"]
    seq = video.sequence_editor_create()
    strip = seq.strips.new_image("Frames",str(frame_path(folder,j,0)),1,1)
    for i in range(1,j["total"]):
        strip.elements.append(frame_path(folder,j,i).name)
    strip.frame_final_duration = j["total"]
    update(state="encoding")
    bpy.context.window.scene = video
    bpy.ops.render.render(animation=True,scene=video.name)
    update()
    target = folder/(folder.name+".mp4")
    if not target.exists():
        os.replace(tmp/"video.mp4",target)


def render(folder,tmp,j,s,p,update):
    import bpy
    override = j.get("camera_override",True)
    if override:
        for marker in s.timeline_markers:
            marker.camera = None
    device = configure(s,j)
    update(device=device)
    thumb = bpy.data.scenes.new("H12 preview")
    thumb.view_settings.view_transform = "Standard"
    thumb.render.image_settings.file_format = "JPEG"
    thumb.render.image_settings.quality = 85
    for i in range(j["total"]):
        path = frame_path(folder,j,i)
        if path.exists():
            if not path.with_suffix(".preview").exists():
                preview(path,tmp/"thumb.jpg",thumb)
            continue
        update()
        before = time.monotonic()
        t = j["frame_start"]+i*j["source_fps"]/j["fps"]
        s.frame_set(int(t),subframe=t-int(t))
        if override:
            s.camera = s.objects[j["camera_name"]]
        for name in j["exclude_objects"]:
            s.objects[name].hide_render = True
        temp = tmp/path.name
        s.render.filepath = str(temp)
        bpy.ops.render.render(write_still=True,scene=s.name)
        update()
        preview(temp,tmp/"thumb.jpg",thumb)
        os.replace(temp.with_suffix(".preview"),path.with_suffix(".preview"))
        os.replace(temp,path)
        elapsed = time.monotonic()-before
        count = p["done"]+1
        if device=="GPU (renderer unavailable)":
            device = graphics_device()
        update(done=count,device=device,last_frame_seconds=elapsed,estimated_remaining_seconds=(j["total"]-count)*elapsed)
    if j["format"]=="mp4":
        encode(folder,tmp,j,update)


def main(folder):
    import bpy
    guard = lock(folder/"worker.lock")
    if not guard:
        return
    with guard:
        progress = folder/"progress.json"
        p = read(progress)

        def update(**changes):
            p.update(changes)
            atomic(progress,dict(p,heartbeat=time.time()))
            if (folder/"cancel").exists():
                raise Canceled()

        try:
            # Holding the lock: leftovers of a killed or crashed worker are unused.
            clean_work(folder)
            with awake() as state, tempfile.TemporaryDirectory(dir=folder,prefix=WORK) as temp:
                mark_work(temp)
                update(started=True,keep_awake=state)
                j = read(folder/"job.json")
                bpy.ops.wm.open_mainfile(filepath=str(folder/"source.blend"),load_ui=False,use_scripts=False)
                s = bpy.data.scenes[j["scene"]]
                bpy.context.window.scene = s
                # Exclusions take precedence over H11 visibility keys during rendering.
                from export_glb import curves
                for name in j["exclude_objects"]:
                    obj = s.objects[name]
                    for curve in curves(obj):
                        if curve.data_path=="hide_render":
                            curve.mute = True
                    obj.hide_render = True
                # File Output nodes must never write to the original scene's destinations.
                for tree in bpy.data.node_groups:
                    for node in tree.nodes:
                        if node.type=="OUTPUT_FILE":
                            node.mute = True

                def heartbeat(*_):
                    atomic(progress,dict(p,heartbeat=time.time()))
                bpy.app.handlers.render_post.append(heartbeat)
                if j["format"]=="glb":
                    from export_glb import export
                    export(folder,Path(temp),j,s,update)
                else:
                    render(folder,Path(temp),j,s,p,update)
            p.update(state="done",estimated_remaining_seconds=0)
        except Canceled:
            p.update(state="canceled")
        except Exception as exc:
            import traceback
            trace = traceback.extract_tb(exc.__traceback__)[-1]
            message = p.get("report",{}).get("error") or f"{type(exc).__name__} in {trace.name} at line {trace.lineno}"
            p.update(state="failed",error=message)
            traceback.print_exc()
        finally:
            atomic(progress,dict(p,keep_awake="unavailable"))


if __name__=="__main__":
    main(Path(sys.argv[-1]).parent)
