"""SVG geometry parity and calibration. Run with factory startup."""
import bpy, hashlib, json, math, sys, tempfile, time, tracemalloc, warnings
from pathlib import Path
assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path("blender_addon").resolve()))
from blender_chatgpt_bridge.dispatcher import BridgeContext,dispatch
from blender_chatgpt_bridge.svg_preflight import preflight
from blender_chatgpt_bridge.protocol import BridgeError
warnings.simplefilter("error",DeprecationWarning)
def document(d):
    return '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">'+d+'</svg>'
def path(d):
    return '<path fill-rule="evenodd" d="'+d+'"/>'
def star(n):
    return 'M'+'L'.join('%.3f %.3f'%(50+(30+i%2*10)*math.cos(i*math.pi/n),50+(30+i%2*10)*math.sin(i*math.pi/n)) for i in range(2*n))+'Z'
# Stagger the rows to avoid long collinear edges in the triangulation.
holes=[]
for i in range(16):
    for j in range(16):
        angles=[i*13+j*.7+k*math.pi/2 for k in range(4)]
        holes.append("M"+"L".join("%.3f %.3f"%(5+i*6+math.sin(t),5+j*6+math.cos(t)) for t in angles)+"Z")
outer='M1 1H99V99H1Z'
cases={'crown':path('M10 80L4 10L32 45L50 5L68 45L96 10L90 80Z'),
       'emblem':path(star(8)), 'ornament':path(star(128)),
       'grille':path(outer+''.join(holes)), 'separate':''.join(map(path,holes))}
report={}
def digest(o):
    data=o.data
    rows=([list(v.co) for v in data.vertices]+[list(p.vertices) for p in data.polygons] if o.type=='MESH'
          else [[list(p.co)+list(p.handle_left)+list(p.handle_right) for p in s.bezier_points] for s in data.splines])
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()
with tempfile.TemporaryDirectory() as root:
    ctx=BridgeContext(project_root=root,temp_dir=root)
    folder=Path(root)/"svg"
    folder.mkdir()
    for key,body in cases.items():
        svg=document(body)
        (folder/"test.svg").write_bytes(svg.encode())
        row=report[key]={"bytes":len(svg.encode())}
        tracemalloc.start()
        start=time.perf_counter()
        try:
            checked=preflight(svg.encode())
            row.update(segments=checked.segments,paths=checked.paths,preflight=time.perf_counter()-start)
            for mode in ("curves","mesh"):
                hashes=[]
                for idx,source in enumerate([{"path":"svg/test.svg"},{"svg_content":svg}]):
                    name=key+mode+str(idx)
                    start=time.perf_counter()
                    result=dispatch("import_svg",dict(name=name,mode=mode,target_width=1 if key=="grille" else .2,extrude=.002,
                                    bevel_depth=0 if key=="grille" else .0001,resolution=2,**source),ctx)
                    assert result["source_sha256"]==hashlib.sha256(svg.encode()).hexdigest()
                    hashes.append(digest(bpy.data.objects[name]))
                    row[mode+str(idx)]=time.perf_counter()-start
                assert hashes[0]==hashes[1]
        except BridgeError as error:
            row["error"]=[error.code,error.message]
            if key != "separate" or error.code != "SVG_TOO_COMPLEX":
                raise
        finally:
            row["peak_python_bytes"]=tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            print(key,row,flush=True)
    Path("h10-svg.json").write_text(json.dumps(report,indent=2))
