"""Run ONLY in isolated Blender --background --factory-startup. No file writes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'blender_addon'))
import bpy
assert bpy.app.background and not bpy.data.filepath
from blender_chatgpt_bridge.dispatcher import dispatch, BridgeContext, OPERATIONS
from blender_chatgpt_bridge.protocol import BridgeError
C=BridgeContext()
def call(op,**a): return dispatch(op,a,C)
def inventory(): return tuple(set(x.name for x in getattr(bpy.data,k)) for k in ('objects','curves','meshes'))
def reject(op,**a):
    before=inventory()
    try: call(op,**a)
    except BridgeError: pass
    else: raise AssertionError('Unexpected acceptance '+op)
    assert inventory()==before,'Leaked data'
assert len(OPERATIONS) == 64
assert set(call('get_status')['loaded_operations']) == set(OPERATIONS)
points=[{'co':[0,0,0],'radius':.5},{'co':[0,0,1],'radius':1},{'co':[.5,0,2],'radius':.4}]
for kind in ('bezier','poly','nurbs'):
    name='Test '+kind
    a=call('create_curve',name=name,kind=kind,points=points,resolution=8)
    b=call('get_curve',name=name)
    assert a['revision']==b['revision'] and b['kind']==kind and len(b['points'])==3
    assert abs(b['points'][0]['radius']-.5)<1e-6
    base=dict(name=name,new_name=name+' variant',expected_revision=b['revision'])
    reject('edit_curve',**{**base,'expected_revision':'0'*64},kind=kind,points=points)
    v=call('edit_curve',**base,kind=kind,points=[*points[:2],{'co':[1,0,2]}],resolution=8)
    assert v['revision']!=b['revision'] and call('get_curve',name=name)['revision']==b['revision']
    reject('create_curve',name=name,kind=kind,points=points)
    sweep=call('sweep_profile',**{**base,'new_name':name+' sweep'},radius=.1,bevel_resolution=1,caps=False)
    assert abs(sweep['bevel_depth']-.1)<1e-6
    assert call('get_curve',name=name)['revision']==b['revision']
    m=call('convert_to_mesh',name=sweep['name'],new_name=name+' mesh',expected_revision=sweep['revision'])
    assert m['counts']['faces']>0 and m['counts']['vertices']>0
    assert call('get_curve',name=sweep['name'])['revision']==sweep['revision']
    reject('convert_to_mesh',name=name,new_name=name+' invalid',expected_revision=b['revision'])
    print('PASS',kind,'curve edit, sweep, conversion and counterprobes',m['counts'])
rows=[[[0,0,0],[1,0,0],[1,1,0]],[[0,0,1],[1,0,1],[1,1,1]]]
for closed,count in [(False,2),(True,3)]:
    r=call('loft_profiles',name='Loft '+str(closed),profiles=rows,closed=closed)
    assert r['counts']['vertices']==6 and r['counts']['faces']==count
reject('loft_profiles',name='Degenerate',profiles=[rows[0],rows[0]])
print('PASS loft topology, degenerate rejection, loaded operations')
