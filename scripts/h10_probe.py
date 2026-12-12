"""Run in a disposable factory-startup Blender process only."""
import bpy, json, time, platform, statistics, tracemalloc
from pathlib import Path
assert not bpy.data.filepath and bpy.app.background
s=bpy.context.scene
d=bpy.data
r=s.render
r.resolution_percentage=100
s.eevee.taa_render_samples=2
out=dict(date=time.strftime('%Y-%m-%d'),cpu=platform.processor(),version=bpy.app.version_string,
         catalog_bytes=[188213,182803],samples=2)
def record(k,v):
    out[k]=v
    Path('h10-probe-results.json').write_text(json.dumps(out,indent=2))
for n in [12,24,48,96]:
    times=[]
    tracemalloc.start()
    for _ in range(10):
        start=time.perf_counter()
        lights=[]
        for i in range(n):
            l=d.lights.new('probe','AREA')
            o=d.objects.new('probe',l)
            s.collection.objects.link(o)
            lights.append(l)
        bpy.context.view_layer.update()
        times.append(time.perf_counter()-start)
        for l in lights:d.lights.remove(l,do_unlink=True)
        for o in list(s.objects):
            if o.name.startswith('probe'):d.objects.remove(o,do_unlink=True)
    record('rig'+str(n),dict(seconds=times,python_peak=tracemalloc.get_traced_memory()[1]))
    tracemalloc.stop()
reads=[]
for _ in range(100):
    t=time.perf_counter()
    names=[(o.name,list(o.location)) for o in s.objects]
    reads.append(time.perf_counter()-t)
record('read_p95_p99', [sorted(reads)[i] for i in (94,98)])
def measure(key):
    for w,h in [(512,512),(1920,1080)]:
        r.resolution_x=w
        r.resolution_y=h
        start=time.perf_counter()
        bpy.ops.render.render()
        record(key+'_'+str(w),time.perf_counter()-start)
m=d.materials.new('fog')
assert m.node_tree
g=m.node_tree
v=g.nodes.new('ShaderNodeVolumeScatter')
v.inputs['Density'].default_value=.05
g.links.new(v.outputs[0],g.nodes.get('Material Output').inputs['Volume'])
cube=s.objects['Cube']
cube.data.materials.clear()
cube.data.materials.append(m)
for i in range(1,17):
    if i>1:s.collection.objects.link(cube.copy())
    if i in (1,4,8,16):measure('volume'+str(i))
for o in list(s.objects):
    if o.type=='MESH' and o!=cube:d.objects.remove(o,do_unlink=True)
cube.data.materials.clear()
for i in range(1,7):
    g=d.node_groups.new('probe','CompositorNodeTree')
    for direction in ('INPUT','OUTPUT'):
        g.interface.new_socket(name='Image',in_out=direction,socket_type='NodeSocketColor')
    a=g.nodes.new('NodeGroupInput')
    b=g.nodes.new('NodeGroupOutput')
    glare=g.nodes.new('CompositorNodeGlare')
    glare.inputs['Type'].default_value='Bloom'
    g.links.new(a.outputs[0],glare.inputs[0])
    g.links.new(glare.outputs[0],b.inputs[0])
    s.compositor_effects.new('probe').node_group=g
    if i in (1,3,6):measure('glare'+str(i))
