"""Run in a disposable factory-startup background Blender only."""
import sys, math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'blender_addon'))
import bpy
from blender_chatgpt_bridge.dispatcher import dispatch, BridgeContext
from blender_chatgpt_bridge.protocol import BridgeError

def call(op, **args): return dispatch(op,args,BridgeContext())
name='Phase03_Write_Runtime'
def write(**args): return call('create_or_update_material',material_name=name,**args)
def read(): return call('get_material',material_name=name)
def reject(**args):
    before=read()['revision']
    try: write(**args)
    except BridgeError as e: assert e.code=='VALIDATION_ERROR', e
    else: raise AssertionError('Expected rejection')
    assert read()['revision']==before
r=write(base_color=[.125,.25,.5,1],alpha=.25,roughness=.125,emission_color=[1,.25,.125],emission_strength=2)
m=bpy.data.materials[name]; n=next(n for n in m.node_tree.nodes if n.bl_idname=='ShaderNodeBsdfPrincipled'); n.name='Renamed'
assert tuple(m.diffuse_color)==(.125,.25,.5,.25)
assert n.inputs['Alpha'].default_value==.25
assert tuple(n.inputs['Emission Color'].default_value)==(1,.25,.125,1)
assert n.inputs['Emission Strength'].default_value==2
assert r['shader_values']['emission_strength']==2
write(roughness=.75); assert n.inputs['Roughness'].default_value==.75
write(blend_method='blend'); assert m.surface_render_method=='BLENDED'
write(blend_method='hashed'); assert m.surface_render_method=='DITHERED'
reject(blend_method='clip',roughness=.25)
rgb=m.node_tree.nodes.new('ShaderNodeRGB'); m.node_tree.links.new(rgb.outputs[0],n.inputs['Base Color'])
reject(base_color=[1,0,0,1],roughness=.25)
extra=m.node_tree.nodes.new('ShaderNodeBsdfPrincipled'); reject(roughness=.25)
assert n.inputs['Roughness'].default_value==.75
before=set(bpy.data.materials.keys())
try: call('create_or_update_material',material_name='Phase03_Failed',blend_method='clip')
except BridgeError as e: assert e.code=='VALIDATION_ERROR'
else: raise AssertionError('Expected rejection')
assert set(bpy.data.materials.keys())==before
print('PASS: actual material writes, alpha, emission, renamed shader, render mode, preflight and creation cleanup')
