"""Regression for slotted grilles on flat and extruded SVG caps."""
import bpy, sys, tempfile, math, warnings, time, tracemalloc
from pathlib import Path
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path("blender_addon").resolve()))
from blender_chatgpt_bridge.dispatcher import BridgeContext,dispatch
from blender_chatgpt_bridge.protocol import BridgeError
warnings.simplefilter("error", DeprecationWarning)

def grille(n, rotated):
    angle = math.radians(30 if rotated else 0)
    step = 80/n
    slots = ["M0 0H100V100H0Z"]
    for i in range(n*n):
        cx,cy = 10+i%n*step,10+i//n*step
        points = []
        for u,v in ((-.3,-.12),(.3,-.12),(.3,.12),(-.3,.12)):
            x = cx+step*(u*math.cos(angle)-v*math.sin(angle))
            y = cy+step*(u*math.sin(angle)+v*math.cos(angle))
            points.append(f"{x:.3f} {y:.3f}")
        slots.append("M"+" L".join(points)+"Z")
    return '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100"><path fill-rule="evenodd" d="'+" ".join(slots)+'"/></svg>'

errors=[]
with tempfile.TemporaryDirectory() as root:
    ctx=BridgeContext(project_root=root,temp_dir=root)
    for n,rot in [(8,False),(12,True),(10,False),(16,False),(16,True),(20,True)]:
        for depth in (0,.01):
            name=f"G{n}_{rot}_{depth}"
            if n==20: tracemalloc.start()
            start=time.monotonic()
            try:
                dispatch("import_svg",dict(name=name,svg_content=grille(n,rot),mode="mesh",extrude=depth),ctx)
                mesh=bpy.data.objects[name].data
                cap=sum(f.area for f in mesh.polygons if abs(f.normal.z)>.999)
                expected=(.1**2-.08**2*.6*.24)*(2 if depth else 1)
                assert abs(cap-expected)<expected*.001,(name,cap,expected)
                if n==20:
                    print("bytes, peak Python bytes",len(grille(n,rot)),tracemalloc.get_traced_memory()[1])
                    tracemalloc.stop()
                print(name,len(mesh.polygons),min(f.area for f in mesh.polygons),time.monotonic()-start,flush=True)
            except BridgeError as e:
                print(name,e.code,e.message,flush=True)
                errors.append(name)
assert not errors,errors
