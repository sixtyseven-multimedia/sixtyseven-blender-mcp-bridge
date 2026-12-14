"""H12 follow-up: no scratch left after cancel or a killed worker, unambiguous finished file."""
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4

import bpy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import exports

scratch = tempfile.TemporaryDirectory()
root = Path(scratch.name).resolve()
ctx = BridgeContext(project_root=str(root), temp_dir=str(root))


def call(op,**kw):
    return dispatch(op,kw,ctx)


def start(name,**kw):
    args = dict(name=name,format="mp4",width=128,height=128,engine="CYCLES",samples=1,frame_start=1,
                frame_end=200,operation_id=uuid4().hex,expected_session_id=str(uuid4()))
    args.update(kw)
    return call("start_export",**args)


def directories(folder):
    return sorted(p.name for p in folder.iterdir() if p.is_dir() and not p.name.startswith("profile-"))


def rendering(folder):
    deadline = time.time()+120
    while not list(folder.glob("*.png")):
        assert time.time()<deadline and exports.PROCESSES[folder].poll() is None,"worker did not render"
        time.sleep(.05)
    assert directories(folder),"expected a scratch directory while rendering"


def finished(name):
    exports.PROCESSES[root/"exports"/name].wait(timeout=240)
    return call("get_export",name=name)


# Cancel from the launching session terminates the worker, so it cannot clean up itself.
folder = root/"exports"/"cancel"
start("cancel")
rendering(folder)
result = call("cancel_export",name="cancel")
assert result["state"]=="canceled",result
assert directories(folder)==[],directories(folder)
assert result["estimated_remaining_seconds"] is None,result
assert "file" not in result,result

# A killed worker (crash, shutdown) leaves scratch behind; the resumed worker removes it.
folder = root/"exports"/"crash"
start("crash",frame_end=12)
rendering(folder)
proc = exports.PROCESSES.pop(folder)
proc.kill()
proc.wait()
assert directories(folder)
assert call("get_export",name="crash")["estimated_remaining_seconds"] is None
keep = folder/"keep"
keep.mkdir()
start("crash",frame_end=12,resume=True)
result = finished("crash")
assert result["state"]=="done",result
assert directories(folder)==["keep"],directories(folder)

# Done names the video and its size; a removed video is not advertised.
movie = folder/"crash.mp4"
assert result["file"]=="exports/crash/crash.mp4",result
assert result["file_bytes"]==movie.stat().st_size>0,result
assert movie.read_bytes()[4:8]==b"ftyp" and b"avc1" in movie.read_bytes()
movie.unlink()
assert "file" not in call("get_export",name="crash")
print("PASS h12_cleanup",flush=True)
scratch.cleanup()
