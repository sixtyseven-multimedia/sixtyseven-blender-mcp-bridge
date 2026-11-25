"""Run ONLY in a fresh background Blender with --factory-startup --python-exit-code 1."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'blender_addon'))
import bpy
from blender_chatgpt_bridge.dispatcher import dispatch, BridgeContext
from blender_chatgpt_bridge.protocol import BridgeError

def call(op, **args): return dispatch(op,args,BridgeContext())
m=bpy.data.materials.new('Phase03_Runtime')
m.use_nodes=True
n=next(n for n in m.node_tree.nodes if n.bl_idname=='ShaderNodeBsdfPrincipled')
n.name='Renamed Runtime Shader'
n.inputs['Base Color'].default_value=(.125,.25,.5,1)
m.diffuse_color=(1,0,0,1)
name=m.name
before=(len(bpy.data.materials),len(m.node_tree.nodes),len(m.node_tree.links),len(bpy.data.objects))
a=call('get_material',material_name=name)
assert a==call('get_material',material_name=name)
assert a['principled']['total']==1
node=a['principled']['items'][0]
assert node['name']==n.name
s=next(s for s in node['inputs'] if s['name']=='Base Color')
assert s['default_readable'] and s['default_value']==[.125,.25,.5,1] and not s['linked'],s
assert a['settings']['diffuse_color']==[1,0,0,1]
assert before==(len(bpy.data.materials),len(m.node_tree.nodes),len(m.node_tree.links),len(bpy.data.objects))
n.inputs['Roughness'].default_value=.125
b=call('get_material',material_name=name)
assert a['revision']!=b['revision']
rgb=m.node_tree.nodes.new('ShaderNodeRGB')
m.node_tree.links.new(rgb.outputs[0],n.inputs['Base Color'])
c=call('get_material',material_name=name)
assert b['revision']!=c['revision']
assert next(s for s in c['principled']['items'][0]['inputs'] if s['name']=='Base Color')['linked']
links=call('get_material_graph',material_name=name,domain='links')
assert any(l['from_node']==rgb.name and l['to_node']==n.name for l in links['items'])
for op in ['list_materials','get_material_graph']:
    args={} if op=='list_materials' else {'material_name':name}
    expected=sorted(x.name for x in (bpy.data.materials if op=='list_materials' else m.node_tree.nodes))
    pages=[];offset=0
    for i in range(len(expected)+1):
        page=call(op,**args,limit=1,offset=offset)
        assert page['total']==len(expected) and page['offset']==offset
        pages.extend(x['name'] for x in page['items'])
        nxt=page['next_offset']
        if nxt is None: break
        assert nxt==offset+1
        offset=nxt
    else: raise AssertionError('Pagination did not terminate')
    assert pages==expected,(pages,expected)
try: call('get_material',material_name='Phase03_DOES_NOT_EXIST')
except BridgeError as e: assert e.code=='MATERIAL_NOT_FOUND'
else: raise AssertionError('Missing material accepted')
print('PASS: real Blender material readback, revision, links, pagination, no read mutations, missing material')
