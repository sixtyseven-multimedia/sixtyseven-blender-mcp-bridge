"""Regression tests for marker cameras, malformed status and snapshot rollback."""
from pathlib import Path
import sys
from unittest.mock import patch

import bpy

sys.path.insert(0,str(Path(__file__).parent))
from h12_export import start, wait, call, exports, root, s, pixels, scratch, reject

broken = root/"exports"/"broken"
broken.mkdir(parents=True)
(broken/"progress.json").write_text("{")
assert call("get_export",name="broken")["state"]=="failed"
assert call("get_export")["exports"][0]["state"]=="failed"
real = exports.atomic
for filename in ("job.json","progress.json"):
    def fail(path,data):
        if path.name==filename:
            raise OSError("disk")
        real(path,data)
    with patch.object(exports,"atomic",fail):
        reject(lambda:start("retry"))
    assert not (broken.parent/"retry").exists()
    assert not list(broken.parent.glob(".snapshot-*"))
with patch.object(exports.subprocess,"Popen",side_effect=OSError("launch")):
    reject(lambda:start("retry"))
assert not (broken.parent/"retry").exists()
start("retry")
wait("retry")
assert len(call("get_export")["exports"])==2

first = s.camera
second = first.copy()
s.collection.objects.link(second)
second.location.x = 5
s.timeline_markers.new("first",frame=1).camera = first
s.timeline_markers.new("second",frame=2).camera = second
for fmt in ("png","mp4"):
    for fixed in (False,True):
        name = fmt+str(fixed)
        start(name,fmt,**({"camera_name":second.name} if fixed else {}))
        folder = wait(name)
        for frame in (1,2):
            image = folder/f"{name}_{frame:04d}.png"
            if fmt=="mp4":
                seq = s.sequence_editor_create()
                seq.strips.new_movie("movie",str(folder/(name+".mp4")),1,1)
                s.render.resolution_x = s.render.resolution_y = 128
                s.render.resolution_percentage = 100
                s.render.image_settings.file_format = "PNG"
                image = root/"decoded.png"
                s.render.filepath = str(image)
                s.frame_set(frame)
                bpy.ops.render.render(write_still=True)
                s.sequence_editor_clear()
            red = pixels(image)[4*(64*128+64)]
            assert (red>.5)==(not fixed and frame==1),(fmt,fixed,frame,red)
        assert [m.camera for m in sorted(s.timeline_markers,key=lambda m:m.frame)]==[first,second]
        s.frame_set(1)
print("PASS: fixed and marker cameras in PNG and decoded MP4, corrupt metadata and failed snapshot")
scratch.cleanup()
