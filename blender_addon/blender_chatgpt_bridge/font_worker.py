"""Private executable for first native load of a project font."""
import hashlib
import json
from pathlib import Path
import sys


def _limit_memory():
    maximum = 4 * 1024 ** 3
    if sys.platform != "win32":
        import resource

        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        limit = maximum if hard == resource.RLIM_INFINITY else min(maximum, hard)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        return
    import ctypes as c
    from ctypes import wintypes as w

    class Basic(c.Structure):
        _fields_ = [("process_time", c.c_longlong), ("job_time", c.c_longlong), ("flags", w.DWORD),
                    ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t),
                    ("active", w.DWORD), ("affinity", c.c_size_t), ("priority", w.DWORD),
                    ("scheduling", w.DWORD)]

    class Extended(c.Structure):
        _fields_ = [("basic", Basic), ("io_counters", c.c_ulonglong * 6),
                    ("process_memory", c.c_size_t), ("job_memory", c.c_size_t),
                    ("peak_process", c.c_size_t), ("peak_job", c.c_size_t)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    limits = Extended()
    limits.basic.flags = 0x100
    limits.process_memory = maximum
    if (not job or not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits))
            or not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())):
        raise OSError("Could not constrain the font worker")


def main():
    _limit_memory()
    import bpy

    request_path = Path(sys.argv[-1]).resolve()
    assert bpy.app.background and not bpy.data.filepath and request_path.name == "request.json"
    request = json.loads(request_path.read_text(encoding="utf-8"))
    project = request_path.parent
    assert request["file"] in {"embedded.ttf", "embedded.otf"}
    source = project / request["file"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == request["digest"]
    font = bpy.data.fonts.load(str(source), check_existing=False)
    font.name = "Bridge packed font"
    font.pack()
    if font.packed_file is None or hashlib.sha256(font.packed_file.data).hexdigest() != request["digest"]:
        raise RuntimeError("Packing failed")
    font.filepath = "//fonts/embedded-" + request["digest"][:24] + source.suffix
    font.use_fake_user = True
    # Exercise the native outline path before letting the parent use the font.
    data = bpy.data.curves.new("Font probe", "FONT")
    data.font = font
    data.body = request["text"]
    obj = bpy.data.objects.new("Font probe", data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    if len(mesh.vertices) > 400000:
        raise RuntimeError("Font exceeds the native probe budget")
    bpy.data.meshes.remove(mesh)
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(data)
    bpy.ops.wm.save_as_mainfile(filepath=str(project / "packed.blend"))


if __name__ == "__main__":
    main()
