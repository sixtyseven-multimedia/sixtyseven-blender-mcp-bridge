"""Regression for slotted grilles on flat and extruded SVG caps."""
import bmesh, bpy, sys, tempfile, math, warnings, time, tracemalloc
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


def round_grille(n, overlap=False, pitch=None, radius=None):
    frame = int(n*pitch+20) if pitch else 100
    path = [f"M0 0H{frame}V{frame}H0Z"]
    r = round(24/n, 3)
    diameter = round(48/n, 3)
    if pitch:
        r, diameter = radius, 2*radius
    for i in range(n*n):
        x = 10 + (i%n)*(pitch or 80/n) - (radius or 24/n)
        y = 10 + (i//n)*(pitch or 80/n)
        if overlap and i == 1:
            x -= 70/n
        path.append(f"M{x:.3f} {y:.3f} a{r:.3f} {r:.3f} 0 1 0 {diameter:.3f} 0 "
                    f"a{r:.3f} {r:.3f} 0 1 0 -{diameter:.3f} 0 Z")
    # Rounded relative diameters can differ from 2r. Two large arcs then
    # enclose two major circular segments, not exactly a disk.
    r = max(r, diameter/2)
    theta = math.tau - 2*math.asin(diameter/(2*r))
    area = frame*frame - n*n*r*r*(theta-math.sin(theta))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{frame}mm" height="{frame}mm" '
            f'viewBox="0 0 {frame} {frame}"><path fill-rule="evenodd" d="'+" ".join(path)+'"/></svg>'), area


with tempfile.TemporaryDirectory() as root:
    ctx = BridgeContext(project_root=root, temp_dir=root)
    cases = [(n,None,None) for n in (3,4,5,6,7,8,10,12,16)]
    cases += [(n,p,r) for n in range(17,21) for p,r in ((4,1.2),(6,1),(6,1.5),(6,2))]
    for n,pitch,radius in cases:
        svg, expected = round_grille(n, pitch=pitch, radius=radius)
        for depth in (0, .01):
            name = f"Round{n}_{pitch}_{radius}_{depth}"
            start = time.monotonic()
            try:
                dispatch("import_svg", dict(name=name, svg_content=svg, mode="mesh", extrude=depth), ctx)
            except BridgeError as error:
                assert n > 16 and error.code == "GEOMETRY_REJECTED", (name,error.message)
                assert name not in bpy.data.objects and name not in bpy.data.meshes
                print(name, error.code, error.message, flush=True)
                continue
            mesh = bpy.data.objects[name].data
            elapsed = time.monotonic()-start
            cap = sum(f.area for f in mesh.polygons if f.normal.z > .999)*1e6
            assert math.isclose(cap, expected, rel_tol=.001), (name, cap, expected)
            assert min(f.area for f in mesh.polygons) > 1e-12
            # Euler characteristic of a perforated sheet or its closed extrusion.
            assert len(mesh.vertices)-len(mesh.edges)+len(mesh.polygons) == (1-n*n)*(2 if depth else 1)
            bm = bmesh.new()
            try:
                bm.from_mesh(mesh)
                assert all(v.is_manifold for v in bm.verts)
                assert min(f.calc_area() for f in bm.faces) > 1e-12
                for f in bm.faces:
                    if len(f.verts) == 3:
                        a,b,c = (v.co for v in f.verts)
                        assert (b-a).cross(c-a).length > 2e-12
                if depth:
                    assert all(e.is_manifold for e in bm.edges) and bm.calc_volume(signed=True) > 0
            finally:
                bm.free()
            print(name, len(svg), len(mesh.vertices), cap, elapsed, flush=True)
    for n, overlap in ((3, True), (20, True), (21, False)):
        svg, _ = round_grille(n, overlap)
        try:
            dispatch("import_svg", dict(name="Rejected", svg_content=svg, mode="mesh"), ctx)
        except BridgeError as error:
            assert error.code in {"SVG_UNSUPPORTED_ELEMENT", "SVG_TOO_COMPLEX"}, error
            assert "Rejected" not in bpy.data.objects
        else:
            raise AssertionError((n, overlap))
