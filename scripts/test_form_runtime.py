"""Isolated Blender runtime tests; analytic geometric witnesses and cleanup checks."""
import sys,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'blender_addon'))
import bpy
assert bpy.app.background and not bpy.data.filepath
from blender_chatgpt_bridge.dispatcher import dispatch,BridgeContext
from blender_chatgpt_bridge.protocol import BridgeError
C=BridgeContext()
def call(op,**a):return dispatch(op,a,C)
def inv():return tuple(set(x.name for x in getattr(bpy.data,k)) for k in ('objects','meshes','curves'))
def reject(op,**a):
 before=inv()
 try:call(op,**a)
 except BridgeError:pass
 else:raise AssertionError('Unexpected acceptance '+op)
 assert inv()==before,'Leaked data'
def close(x,y):assert math.isclose(x,y,rel_tol=1e-5,abs_tol=1e-5),(x,y)
p=dict(name='Rect Sweep',path=[[0,0,0],[0,0,2]],profile=[[-1,-.5],[1,-.5],[1,.5],[-1,.5]],up=[1,0,0],caps=True)
s=call('sweep_custom_profile',**p);assert s['counts']==dict(vertices=8,edges=12,faces=6)
d=call('analyze_geometry',name=p['name']);assert d['closed_oriented'];close(abs(d['signed_volume']),4)
reject('sweep_custom_profile',**{**p,'name':'Bad Up','up':[0,0,1]})
reject('sweep_custom_profile',**{**p,'name':'Reversal','path':[[0,0,0],[0,0,2],[0,0,0]]})
for name,x in [('Boolean A',0),('Boolean B',1)]:call('create_primitive',name=name,primitive_type='cube',location=[x,0,0])
a=call('analyze_geometry',name='Boolean A');b=call('analyze_geometry',name='Boolean B');close(abs(a['signed_volume']),8)
args=dict(name='Boolean A',operand_name='Boolean B',expected_revision=a['revision'],operand_revision=b['revision'])
for op,volume in [('union',12),('difference',4),('intersect',4)]:
 r=call('boolean',**args,new_name='Result '+op,operation=op);d=call('analyze_geometry',name=r['name']);assert d['closed_oriented'];close(abs(d['signed_volume']),volume)
 assert call('analyze_geometry',name='Boolean A')['revision']==a['revision'];assert call('analyze_geometry',name='Boolean B')['revision']==b['revision']
 assert not any(x.name.startswith('Bridge Boolean Temporary') for x in bpy.data.objects)
reject('boolean',**{**args,'expected_revision':'0'*64},new_name='Stale',operation='union')
call('set_transform',name='Boolean B',location=[5,0,0]);reject('boolean',**args,new_name='Moved',operation='union')
args['operand_revision']=call('analyze_geometry',name='Boolean B')['revision'];reject('boolean',**args,new_name='Empty',operation='intersect')
call('create_mesh',name='Open Plane',vertices=[[0,0,0],[1,0,0],[1,1,0],[0,1,0]],faces=[[0,1,2,3]])
d=call('analyze_geometry',name='Open Plane');assert d['boundary_edges']==4 and d['signed_volume'] is None
call('add_modifier',object_name='Open Plane',modifier_type='solidify',thickness=.2)
base=call('get_mesh',name='Open Plane');before=inv();e=call('evaluate_mesh',name='Open Plane',limit=2);assert e['counts']['vertices']==8 and e['next_offset']==2;assert inv()==before
assert call('analyze_geometry',name='Open Plane',evaluated=True)['closed_oriented'];assert call('get_mesh',name='Open Plane')['revision']==base['revision']
print('PASS: custom sweep volume, Boolean analytic volumes, stale revisions, empty rejection, evaluated Solidify, diagnostics, cleanup')
