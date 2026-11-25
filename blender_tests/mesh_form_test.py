"""Run ONLY in a separate factory-startup Blender process, not the user's scene.

Exercises real bpy/BMesh through the same dispatcher as the live bridge.
No rendering, file writes, network calls or addon registration.
"""
from pathlib import Path
import sys
import math
import bpy
assert bpy.app.background and not bpy.data.filepath
from mathutils import Vector
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'blender_addon'))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

CTX=BridgeContext()
V=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]]
F=[[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]]
NAME='FormTest_Source'
ALL={'mode':'all'}

def check(condition, message):
    if not condition: raise AssertionError(message)

def call(op, **args): return dispatch(op,args,CTX)

def get(name,domain='vertices',**kw): return call('get_mesh',name=name,domain=domain,**kw)

def reject(op, args, code='VALIDATION_ERROR'):
    objects=set(bpy.data.objects.keys()); meshes=set(bpy.data.meshes.keys())
    try: call(op,**args)
    except BridgeError as exc: check(exc.code==code, f'Expected {code}, got {exc.code}: {exc.message}')
    else: raise AssertionError(f'Unexpected success: {op} {args}')
    check(set(bpy.data.objects.keys())==objects,'Failure leaked an object')
    check(set(bpy.data.meshes.keys())==meshes,'Failure leaked a mesh')
    check(get(NAME)['revision']==REV,'Failure mutated source mesh')

def edit(op, suffix, **fields):
    name='FormTest_'+suffix
    result=call('edit_mesh',name=NAME,new_name=name,expected_revision=REV,operation=op,**fields)
    obj=bpy.data.objects[name]
    check(obj.data != bpy.data.objects[NAME].data,'Variant shares source mesh')
    check(result['name']==name and result['revision']==get(name)['revision'],'Incorrect result identity/revision')
    check(get(NAME)['revision']==REV,'Success mutated source mesh')
    check(obj.data.materials[0]==MAT,'Variant lost source material')
    bpy.context.view_layer.update()
    check((obj.matrix_world.translation-bpy.data.objects[NAME].matrix_world.translation).length<1e-5,'Variant lost source position')
    for p in obj.data.polygons: check(p.area>1e-12,'Degenerate result face')
    print('PASS:',op,result['counts'],flush=True)
    return result,obj

check(bpy.app.background,'Run this script only in a separate background process')
created=call('create_mesh',name=NAME,vertices=V,faces=F,location=[2,3,4])
source=bpy.data.objects[NAME]
MAT=bpy.data.materials.new('FormTest_Material'); source.data.materials.append(MAT)
bpy.context.view_layer.update()
REV=get(NAME)['revision']
check(created['counts']=={'vertices':8,'edges':12,'faces':6},'Cube topology incorrect')
check(len(REV)==64,'Missing SHA-256 revision')
first=get(NAME,limit=3); second=get(NAME,offset=first['next_offset'],limit=5)
check([e['index'] for e in first['elements']+second['elements']]==list(range(8)), 'Pagination skipped or duplicated indices')
check(second['next_offset'] is None and first['revision']==second['revision'],'Pagination end/revision wrong')
check(get(NAME,'edges')['counts']['edges']==12 and len(get(NAME,'faces')['elements'])==6,'Topology read incomplete')
print('PASS: free mesh creation, topology read, pagination',flush=True)

r,o=edit('bevel','Bevel',selection=ALL,offset=0.15,segments=2)
check(r['counts']['vertices']>8 and r['counts']['faces']>6 and r['geometry_changed'],'Bevel did not add topology')
check(any(0.7<abs(v.co.x)<0.999 for v in o.data.vertices),'Bevel failed to round geometry')
r,o=edit('subdivide','Subdivide',selection=ALL,cuts=1)
check(r['counts']=={'vertices':26,'edges':48,'faces':24},f'Unexpected cube subdivision: {r["counts"]}')
r,o=edit('translate','Translate',selection={'mode':'indices','indices':[6]},delta=[0,0,0.25])
actual=[tuple(v.co) for v in o.data.vertices]
for i,v in enumerate(actual):
    expected=Vector(V[i])+ (Vector((0,0,0.25)) if i==6 else Vector((0,0,0)))
    check((Vector(v)-expected).length<1e-5,f'Wrong vertex modified at index {i}')
# Pick top face by actual topology, not hardcoded UI selection.
top=next(e['index'] for e in get(NAME,'faces')['elements'] if all(V[i][2]==1 for i in e['value']))
r,o=edit('extrude','Extrude',selection={'mode':'indices','indices':[top]},delta=[0,0,1])
check(r['counts']['vertices']>8 and r['counts']['faces']>6,'Extrude did not add topology')
check(abs(max(v.co.z for v in o.data.vertices)-2)<1e-5,'Extrude did not move top face as requested')
r,o=edit('inset','Inset',selection={'mode':'indices','indices':[top]},thickness=0.2)
check(r['counts']['vertices']>8 and r['counts']['faces']>6,'Inset did not add topology')
check(any(abs(v.co.z-1)<1e-5 and abs(v.co.x)<0.99 and abs(v.co.y)<0.99 for v in o.data.vertices),'Inset did not produce inner top vertices')
r,o=edit('smooth','Smooth',selection=ALL,factor=0.25,iterations=1)
check(r['counts']==created['counts'] and r['geometry_changed'],'Smooth failed to change coordinates without changing topology')
check(max(v.co.length for v in o.data.vertices)<math.sqrt(3),'Smooth failed to shrink cube corners')
r,o=edit('bisect','Bisect',plane_point=[0,0,0],plane_normal=[1,0,0])
check(r['counts']['vertices']>8,'Bisect produced no new vertices')
check(any(abs(v.co.x)<1e-6 for v in o.data.vertices) and min(v.co.x for v in o.data.vertices)<0<max(v.co.x for v in o.data.vertices),'Bisect failed to retain both sides and create cut')
# Recalculate on a cube with one inverted face to avoid a false positive on already-correct normals.
wrong='FormTest_Inverted'; wrong_faces=[list(f) for f in F]; wrong_faces[1].reverse()
call('create_mesh',name=wrong,vertices=V,faces=wrong_faces)
wrong_obj=bpy.data.objects[wrong]
check(any(p.normal.dot(p.center)<0 for p in wrong_obj.data.polygons),'Bad-normal fixture not actually inverted')
wrong_rev=get(wrong)['revision']
res=call('edit_mesh',name=wrong,new_name='FormTest_FixedNormals',expected_revision=wrong_rev,operation='recalculate_normals')
check(all(p.normal.dot(p.center)>0 for p in bpy.data.objects[res['name']].data.polygons),'Normal repair failed')
check(get(wrong)['revision']==wrong_rev,'Normal repair changed source')
print('PASS: recalculate_normals',flush=True)
res=call('set_shading',name=NAME,new_name='FormTest_SmoothShading',expected_revision=REV,mode='smooth')
check(res['smooth_faces']==6 and all(p.use_smooth for p in bpy.data.objects[res['name']].data.polygons),'Smooth shading not applied')
check(get(NAME)['smooth_faces']==0,'Smooth shading changed original')
res2=call('set_shading',name=res['name'],new_name='FormTest_FlatShading',expected_revision=res['revision'],mode='flat')
check(res2['smooth_faces']==0 and not any(p.use_smooth for p in bpy.data.objects[res2['name']].data.polygons),'Flat shading not applied')
print('PASS: smooth and flat shading',flush=True)

base={'name':NAME,'new_name':'FormTest_Rejected','expected_revision':REV,'operation':'bevel','selection':ALL,'offset':0.1}
reject('edit_mesh',{**base,'expected_revision':'0'*64})
reject('edit_mesh',{**base,'selection':{'mode':'indices','indices':[999]}})
reject('edit_mesh',{**base,'new_name':NAME})
reject('edit_mesh',{**base,'new_name':'FormTest_Bevel'},'OBJECT_NAME_CONFLICT')
reject('edit_mesh',{**base,'offset':0})
reject('edit_mesh',{**base,'operation':'bisect','plane_point':[0,0,0],'plane_normal':[0,0,0]})
reject('edit_mesh',{**base,'operation':'execute_python'})
reject('create_mesh',{'name':'FormTest_Degenerate','vertices':[[0,0,0],[1,0,0],[2,0,0]],'faces':[[0,1,2]]})
reject('create_mesh',{'name':'FormTest_Invalid','vertices':V,'faces':[[0,1,100]]})
reject('get_mesh',{'name':NAME,'offset':9})
# An index may be valid in the old geometry but not its new revision.
reject('edit_mesh',{**base,'name':'FormTest_Bevel','expected_revision':REV})
# Reject actual shape-key data rather than silently dropping it.
source.shape_key_add(name='Basis')
reject('edit_mesh',base)
check(source.data.shape_keys is not None,'Shape key lost on rejection')
print('PASS: 12 runtime counterprobes, no leaked data or source mutation',flush=True)
print('PASS: Blender mesh form test complete',flush=True)
