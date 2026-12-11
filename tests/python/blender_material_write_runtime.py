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

# H9 E1: these fields follow the fixed Principled identifier mapping and join the same rollback journal.
new_name = "H9_Principled_Runtime"
expanded = call("create_or_update_material", material_name=new_name,
                ior=1.5, diffuse_roughness=0.25, specular_tint=[0.25, 0.5, 0.75],
                anisotropic=0.5, anisotropic_rotation=0.25, coat_weight=0.5, coat_roughness=0.125,
                coat_ior=1.5, coat_tint=[0.75, 0.5, 0.25], sheen_weight=0.5,
                sheen_roughness=0.25, sheen_tint=[0.25, 0.5, 0.75], subsurface_weight=0.25,
                subsurface_radius=[1, 0.25, 0.125], subsurface_scale=0.125, subsurface_ior=1.5,
                subsurface_anisotropy=0.25, thin_film_thickness=320, thin_film_ior=1.5,
                thin_wall=True, transmission_dispersion_scale=0.25, distribution="GGX",
                subsurface_method="RANDOM_WALK_SKIN", displacement_method="BUMP",
                use_backface_culling=True, thickness_mode="SLAB", pass_index=18)
assert len(expanded["shader_values"]) == 27
assert expanded["shader_values"]["specular_tint"] == (0.25, 0.5, 0.75, 1)
assert expanded["shader_values"]["subsurface_radius"] == (1, 0.25, 0.125)
assert expanded["shader_values"]["thin_wall"] is True
assert bpy.data.materials[new_name].pass_index == 18

target = bpy.data.materials[new_name]
shader = next(n for n in target.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
rgb = target.node_tree.nodes.new("ShaderNodeRGB")
target.node_tree.links.new(rgb.outputs[0], shader.inputs["Specular Tint"])
old_roughness = shader.inputs["Roughness"].default_value
try:
    call("create_or_update_material", material_name=new_name, roughness=0.125,
         specular_tint=[0.25, 0.5, 0.75], pass_index=42)
except BridgeError as error:
    assert error.code == "VALIDATION_ERROR"
else:
    raise AssertionError("A linked E1 input must reject the entire material change")
assert shader.inputs["Roughness"].default_value == old_roughness and target.pass_index == 18
print("PASS: E1 writes all 27 new properties and rejects linked extensions before touching legacy inputs or material settings")
