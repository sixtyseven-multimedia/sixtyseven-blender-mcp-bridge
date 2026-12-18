"""Validate and snapshot on the main thread. All rendering runs out of process."""
import base64
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import tempfile
from uuid import UUID, uuid4

from ..export_io import atomic, clean_work, frame_path, lock, read
from ..protocol import BridgeError

PROCESSES = {}
ACTIVE = {"running", "encoding"}
ENGINES = {"EEVEE":"BLENDER_EEVEE", "WORKBENCH":"BLENDER_WORKBENCH", "CYCLES":"CYCLES"}
LIMITS = {"texture_max_size":(256,4096), "frame_start":(0,1048574), "frame_end":(0,1048574), "preview_frame":(0,1048574),
          "width":(64,4096), "height":(64,4096), "samples":(1,4096), "quality":(1,100)}
GLB = {"bake_materials","animation","compress","cameras","lights","profile","texture_max_size"}
FLAGS = {"bake_materials","animation","compress","cameras","lights","transparent_background", "resume", "validate_only"}
COMMON = {"name", "format", "operation_id", "expected_session_id"}
OPTIONS = GLB | (set(LIMITS) - {"preview_frame"}) | FLAGS | {"fps","camera_name","engine","exclude_objects"}


def require(ok, message="Invalid export settings.", code="VALIDATION_ERROR"):
    if not ok:
        raise BridgeError(code, message, status=409 if code != "VALIDATION_ERROR" else 400)


def valid_name(value):
    return (isinstance(value,str) and re.fullmatch("[A-Za-z0-9_-]{1,48}", value)
            and not re.fullmatch("CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]",value,re.I))


def validate(operation, a):
    require(isinstance(a,dict))
    if operation == "get_export":
        require(not a or "name" in a and a.keys() <= {"name","preview_frame"})
        if not a:
            return a
    elif operation == "cancel_export":
        require(a.keys() == {"name"})
    else:
        require(COMMON <= a.keys() <= COMMON | OPTIONS)
        require(isinstance(a["operation_id"],str) and re.fullmatch("[A-Za-z0-9_-]{1,64}",a["operation_id"]))
        try:
            require(str(UUID(str(a["expected_session_id"]))) == a["expected_session_id"])
        except ValueError:
            require(False)
        require(a["format"] in ("jpeg","png","mp4","glb"))
        if a["format"]=="glb":
            require(not a.keys() & {"width","height","fps","samples","engine","transparent_background","quality","camera_name"})
            require(a.get("profile","web") in ("web","full"))
            require(a.get("animation",True) or not a.keys() & {"frame_start","frame_end"})
        else:
            require(not GLB & a.keys())
        require("transparent_background" not in a or a["format"] == "png")
        require(all(type(a[k]) is bool for k in FLAGS & a.keys()))
        require(a.get("engine","CYCLES") in (*ENGINES,*ENGINES.values()))
        fps = a.get("fps",1)
        require(type(fps) in (float,int) and .001 <= fps <= 32767)
        names = a.get("exclude_objects",[])
        require(isinstance(names,list) and len(names)<=32)
        require(all(isinstance(n,str) and 1<=len(n)<=255 for n in names+[a.get("camera_name","-")]))
    require(valid_name(a.get("name")))
    for k in LIMITS.keys() & a.keys():
        lo, hi = LIMITS[k]
        require(type(a[k]) is int and lo <= a[k] <= hi)
    return a


def directory(ctx, name=None):
    require(ctx.project_root, "Configure a project root.", "PROJECT_ROOT_NOT_CONFIGURED")
    root = Path(ctx.project_root).expanduser().resolve()
    require(root.is_dir(), "Project folder missing.", "PROJECT_ROOT_NOT_CONFIGURED")
    path = root / "exports"
    for p in (path, path/name) if name else (path,):
        require(not p.is_symlink() and p.resolve()==p and not getattr(p,"is_junction",lambda:False)(),
                "Unsafe export path.", "PATH_OUTSIDE_PROJECT_ROOT")
    return path/name if name else path


def settings(a):
    import bpy
    s = bpy.context.scene
    r = s.render
    for name in a.get("exclude_objects",[]):
        require(name in s.objects,"Unknown excluded object.","OBJECT_NOT_FOUND")
    missing = [v.name for group in (bpy.data.images,bpy.data.fonts) for v in group
               if v.users and not v.packed_file and v.filepath and v.filepath != "<builtin>"
               and getattr(v,"source","FILE") in ("FILE","MOVIE","SEQUENCE")
               and not Path(bpy.path.abspath(v.filepath,library=v.library)).is_file()]
    require(not missing,"Missing external assets: "+", ".join(missing)[:360],"FILE_NOT_FOUND")
    if a["format"]=="glb":
        from ..export_glb import animated
        for obj in s.objects:
            if obj.name in a.get("exclude_objects",[]) or (obj.hide_render and not obj.animation_data):
                continue
            if getattr(obj.data,"shape_keys",None):
                unsafe = [m.name for m in obj.modifiers if m.show_render and m.type!="ARMATURE"]
                require(not unsafe,f"{obj.name}: shape keys cannot be applied with modifiers {', '.join(unsafe)[:240]}.")
        web = a.get("profile","web")=="web"
        j = dict(bake_materials=True,animation=animated(s),profile="web" if web else "full",compress=web,
                 cameras=True,lights=True,exclude_objects=[])
        if web:
            j["texture_max_size"] = 2048
        j.update(a)
        validate("start_export",j)
        if j["animation"]:
            j.setdefault("frame_start",s.frame_start)
            j.setdefault("frame_end",s.frame_end)
            require(0<=j["frame_end"]-j["frame_start"]<7200)
        return dict(j,total=1,scene=s.name)
    source = r.fps/r.fps_base
    engine = a.get("engine",r.engine)
    engine = ENGINES.get(engine,engine)
    camera = s.objects.get(a["camera_name"]) if "camera_name" in a else s.camera
    require(camera and camera.type=="CAMERA","Select an existing camera.","CAMERA_NOT_FOUND")
    addon = bpy.context.preferences.addons.get("cycles")
    j = dict(frame_start=s.frame_start, frame_end=s.frame_end, fps=source,
             width=r.resolution_x*r.resolution_percentage//100, height=r.resolution_y*r.resolution_percentage//100,
             samples=s.cycles.samples if engine=="CYCLES" else s.eevee.taa_render_samples,
             camera_name=camera.name, quality=max(1,r.image_settings.quality),exclude_objects=[])
    j.update(a)
    j["engine"] = engine
    validate("start_export",j)
    require(j["frame_end"]>=j["frame_start"])
    require(j["format"]!="mp4" or not (j["width"]%2 or j["height"]%2),"MP4 requires even dimensions.")
    total = math.floor((j["frame_end"]-j["frame_start"])*j["fps"]/source+1e-8)+1
    require(total<=7200,"Maximum 7200 output frames.")
    gpu = addon.preferences.compute_device_type if addon and s.cycles.device=="GPU" else "NONE"
    return dict(j,total=total,camera_override="camera_name" in a,source_fps=source,gpu=gpu,scene=s.name)


def worker_locked(folder):
    path = folder/"worker.lock"
    if path.is_symlink():
        return False
    try:
        probe = lock(path,create=False)
    except PermissionError:
        return True
    if probe is None:
        return path.exists()
    probe.close()
    return False


def progress_record(folder):
    path = folder/"progress.json"
    # Windows may transiently deny opening the target during atomic replacement.
    for delay in (0, .002, .005, .01, .02):
        if delay:
            time.sleep(delay)
        try:
            result = read(path)
            if isinstance(result,dict) and result.get("state") in ACTIVE | {"done","failed","canceled","interrupted"}:
                return result
            break
        except OSError:
            continue
        except (ValueError,TypeError,RecursionError):
            break
    proc = PROCESSES.get(folder)
    if worker_locked(folder) or (proc and proc.poll() is None):
        return dict(name=folder.name,state="running",progress_pending=True,error=None,
                    output=f"exports/{folder.name}/")
    require(path.is_file(),"Unknown export.","FILE_NOT_FOUND")
    return dict(name=folder.name,state="failed",error="Unreadable progress.json",
                output=f"exports/{folder.name}/",keep_awake="unavailable")


def status(folder):
    result = progress_record(folder)
    if result["state"] in ACTIVE and not result.get("progress_pending"):
        proc = PROCESSES.get(folder)
        dead = proc is not None and proc.poll() is not None
        if not result.get("started") and not dead:
            try:
                if time.time()-(folder/"progress.json").stat().st_mtime<=60:
                    return result
            except OSError:
                return result
        if not worker_locked(folder):
            # The worker may have committed the terminal state since the first read.
            result = progress_record(folder)
            if result["state"] in ACTIVE and not result.get("progress_pending") and not worker_locked(folder):
                result.update(state="canceled" if (folder/"cancel").exists() else "interrupted",
                              keep_awake="unavailable")
    result.pop("started",None)
    if result["state"] not in ACTIVE | {"done"} and "estimated_remaining_seconds" in result:
        result["estimated_remaining_seconds"] = None
    if result["state"]=="done" and result.get("format") in ("mp4","glb"):
        name = f"{folder.name}.{result['format']}"
        target = folder/name
        if target.is_file() and not target.is_symlink():
            result.update(file=f"exports/{folder.name}/{name}",file_bytes=target.stat().st_size)
    return result


def entries(ctx):
    root = directory(ctx)
    if root.is_dir():
        for d in root.iterdir():
            if valid_name(d.name) and not d.is_symlink() and (d/"progress.json").is_file():
                yield status(directory(ctx,d.name))


def get(a,ctx):
    if not a:
        return {"exports":list(entries(ctx))}
    folder = directory(ctx,a["name"])
    result = status(folder)
    if "preview_frame" in a:
        j = read(folder/"job.json")
        require(j["format"]!="glb","GLB has no frame previews.")
        i = a["preview_frame"]-j["frame_start"]
        require(0<=i<j["total"] and frame_path(folder,j,i).is_file())
        path = frame_path(folder,j,i).with_suffix(".preview")
        require(path.is_file() and not path.is_symlink() and path.stat().st_size<1048576,
                "Preview unavailable.","FILE_NOT_FOUND")
        result.update(image_base64=base64.b64encode(path.read_bytes()).decode(),mime_type="image/jpeg")
    return result


def cancel(a,ctx):
    folder = directory(ctx,a["name"])
    result = status(folder)
    was_active = result["state"] in ACTIVE
    if was_active:
        if not (folder/"cancel").exists():
            (folder/"cancel").touch(exist_ok=False)
        proc = PROCESSES.get(folder)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        result = status(folder)
    # A terminated worker cannot remove its own scratch files. A finished or failed export is
    # left exactly as it is: cancelling it must not touch anything in its folder.
    if was_active and not worker_locked(folder):
        clean_work(folder)
    return result


def busy(ctx):
    return any(entry["state"] in ACTIVE for entry in entries(ctx))


def launch(binary,folder):
    keys = {"PATH","SYSTEMROOT","WINDIR","SYSTEMDRIVE","TMP","TEMP","TMPDIR","HOME","USERPROFILE"}
    env = {k:v for k,v in os.environ.items() if k.upper() in keys}
    env["BLENDER_USER_RESOURCES"] = str(folder/("profile-"+uuid4().hex))
    script = Path(__file__).resolve().parents[1]/"export_worker.py"
    command = [binary,"--background","--factory-startup","--disable-autoexec",
               "--python-exit-code","1","--python",str(script),"--",str(folder/"job.json")]
    try:
        PROCESSES[folder] = subprocess.Popen(command,cwd=folder,env=env,stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except OSError as exc:
        raise BridgeError("RENDER_FAILED","Worker launch failed.") from exc


def start(a,ctx):
    import bpy
    folder = directory(ctx,a["name"])
    root = folder.parent
    resume = a.get("resume",False)
    dry = a.get("validate_only",False)
    if resume:
        require((folder/"job.json").is_file() and (folder/"source.blend").is_file(),"Snapshot missing.")
        require(all(not f.is_symlink() and not getattr(f,"is_junction",lambda:False)() for f in folder.iterdir()))
        j = read(folder/"job.json")
        validate("start_export",{k:v for k,v in j.items() if k in COMMON|OPTIONS})
        require(j["format"]!="glb" or not j["animation"] or 0<=j["frame_end"]-j["frame_start"]<7200)
        require(j["name"]==folder.name and type(j["total"]) is int and 1<=j["total"]<=7200)
        for key in a.keys()-{"resume","validate_only","operation_id","expected_session_id"}:
            if key=="camera_name":
                require(j.get("camera_override",True),"Cannot change marker cameras on resume.")
            value = ENGINES.get(a[key],a[key]) if key=="engine" else a[key]
            require(value==j.get(key),"Resume settings differ.")
    else:
        require(not folder.exists(),"Export already exists.","TARGET_ALREADY_EXISTS")
        j = settings(a)
    if j["format"]=="glb":
        missing = not (folder/(folder.name+".glb")).exists()
        need = max(64*1024**2, 2*(folder/"source.blend").stat().st_size if resume else 0)
    else:
        missing = j["total"] - (sum(frame_path(folder,j,i).is_file() for i in range(j["total"])) if resume else 0)
        # Include the retained PNG sequence, JPEG previews and video encoding workspace.
        width, height = j["width"], j["height"]
        need = missing*(width*height*4 + min(512,width)*min(512,height)*4 + 8192)
        if j["format"]=="mp4":
            need += width*height*j["total"]*4
    if not resume:
        source = Path(bpy.data.filepath)
        need += max(16*1024**2, 3*source.stat().st_size if source.is_file() else 0)
    require(shutil.disk_usage(root.parent).free>need,"Insufficient disk space.","BUDGET_EXCEEDED")
    if dry:
        require(not busy(ctx),"Export already running.")
        return {"valid":True,"total":j["total"],"estimated_bytes":need}
    root.mkdir(exist_ok=True)
    guard = lock(root/".start.lock")
    require(guard,"Export start in progress.")
    with guard:
        require(not busy(ctx),"Export already running.")
        if resume:
            movie_missing = j["format"]=="mp4" and not (folder/(folder.name+".mp4")).is_file()
            if status(folder)["state"]=="done" and not missing and not movie_missing:
                return status(folder)
            (folder/"cancel").unlink(missing_ok=True)
        count = (sum(frame_path(folder,j,i).is_file() for i in range(j["total"]))
                 if resume and j["format"]!="glb" else 0)
        progress = dict(name=folder.name,format=j["format"],state="running",done=count,total=j["total"],
                        output="exports/"+folder.name+"/",last_frame_seconds=None,estimated_remaining_seconds=None,
                        engine=j.get("engine","GLTF"),device="CPU",keep_awake="unavailable",error=None)
        for key,proc in list(PROCESSES.items()):
            if proc.poll() is not None:
                del PROCESSES[key]
        if resume:
            progress["snapshot_seconds"] = j["snapshot_seconds"]
            atomic(folder/"progress.json",progress)
            try:
                launch(bpy.app.binary_path,folder)
            except BridgeError:
                atomic(folder/"progress.json",dict(progress,state="failed",error="Worker launch failed"))
                raise
        else:
            # Stage at the same depth so relative asset references survive publication.
            try:
                with tempfile.TemporaryDirectory(dir=root,prefix=".snapshot-") as staging:
                    stage = Path(staging)
                    before = time.monotonic()
                    saved = bpy.ops.wm.save_as_mainfile(filepath=str(stage/"source.blend"),
                            copy=True,compress=False,relative_remap=True,check_existing=False)
                    require("FINISHED" in saved,"Snapshot failed.","RENDER_FAILED")
                    progress["snapshot_seconds"] = j["snapshot_seconds"] = time.monotonic()-before
                    atomic(stage/"job.json",j)
                    atomic(stage/"progress.json",progress)
                    require(not folder.exists(),"Export already exists.","TARGET_ALREADY_EXISTS")
                    stage.rename(folder)
                    try:
                        launch(bpy.app.binary_path,folder)
                    except BridgeError:
                        # Only roll back this newly created snapshot, never a resumed job.
                        folder.rename(stage)
                        raise
            except (OSError,RuntimeError) as exc:
                raise BridgeError("RENDER_FAILED","Could not prepare export snapshot.") from exc
        return progress
