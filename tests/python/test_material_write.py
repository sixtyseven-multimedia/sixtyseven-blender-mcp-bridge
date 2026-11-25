import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'blender_addon'))
from blender_chatgpt_bridge.dispatcher import dispatch, BridgeContext
from blender_chatgpt_bridge.operations import materials
from blender_chatgpt_bridge.protocol import BridgeError

class Socket:
    def __init__(self, value):
        self.value=value; self.is_linked=False; self.fail=False; self.ignore=False
    @property
    def default_value(self): return self.value
    @default_value.setter
    def default_value(self, value):
        if self.fail and value != self.value: raise ValueError('injected failure')
        if not self.ignore: self.value=value

class DB(dict):
    def new(self,name):
        m=NS(name=name,use_nodes=True,library=None,diffuse_color=(.8,.8,.8,1),surface_render_method='DITHERED',blend_method='HASHED')
        m.node_tree=NS(nodes=[NS(name='Renamed',bl_idname='ShaderNodeBsdfPrincipled',inputs={k:Socket(v) for k,v in {'Base Color':(.8,.8,.8,1),'Alpha':1.,'Roughness':.5,'Metallic':0.,'Emission Color':(1,1,1,1),'Emission Strength':0.}.items()})])
        self[name]=m; return m
    def remove(self,m): del self[m.name]

class MaterialWriteTests(unittest.TestCase):
    def setUp(self):
        self.db=DB(); self.m=self.db.new('M'); self.s=self.m.node_tree.nodes[0].inputs
        p=patch.object(materials,'_bpy',return_value=NS(data=NS(materials=self.db))); p.start(); self.addCleanup(p.stop)
    def call(self, **args): return dispatch('create_or_update_material',{'material_name':'M',**args},BridgeContext())
    def rejected(self, code='VALIDATION_ERROR', **args):
        with self.assertRaises(BridgeError) as e: self.call(**args)
        self.assertEqual(e.exception.code,code)
    def test_color_alpha_emission(self):
        try:
            r=self.call(base_color=[.2,.4,.6,1],alpha=.25,emission_color=[1,.3,.1],emission_strength=2)
        except BridgeError as exc:
            self.fail(f'Valid material write rejected: {exc.code}: {exc}')
        self.assertEqual(tuple(self.m.diffuse_color),(.2,.4,.6,.25)); self.assertEqual(self.s['Alpha'].value,.25)
        self.assertEqual(tuple(self.s['Emission Color'].value),(1,.3,.1,1)); self.assertEqual(self.s['Emission Strength'].value,2)
        self.assertEqual(r['shader_values']['alpha'],.25); self.assertEqual(r['shader_name'],'Renamed')
        self.assertEqual(self.s['Roughness'].value,.5)
    def test_preflight(self):
        self.s['Emission Color'].is_linked=True
        self.rejected(roughness=.8,emission_color=[1,0,0]); self.assertEqual(self.s['Roughness'].value,.5)
        del self.s['Emission Color']; self.rejected(roughness=.8,emission_color=[1,0,0]); self.assertEqual(self.s['Roughness'].value,.5)
        self.m.node_tree.nodes.append(NS(name='other',bl_idname='ShaderNodeBsdfPrincipled')); self.rejected(roughness=.8)
    def test_rollback(self):
        self.s['Emission Strength'].fail=True
        self.rejected('BLENDER_CONTEXT_ERROR',roughness=.8,emission_strength=2); self.assertEqual(self.s['Roughness'].value,.5)
        self.s['Emission Strength'].fail=False; self.s['Emission Strength'].ignore=True
        self.rejected('BLENDER_CONTEXT_ERROR',roughness=.8,emission_strength=2); self.assertEqual(self.s['Roughness'].value,.5)
    def test_modes(self):
        self.call(blend_method='blend'); self.assertEqual(self.m.surface_render_method,'BLENDED')
        self.call(blend_method='hashed'); self.assertEqual(self.m.surface_render_method,'DITHERED')
        for mode in ('opaque','clip'): self.rejected(blend_method=mode,roughness=.8)
        self.assertEqual(self.s['Roughness'].value,.5)
    def test_creation_cleanup(self):
        with self.assertRaises(BridgeError): dispatch('create_or_update_material',{'material_name':'new','blend_method':'clip'},BridgeContext())
        self.assertEqual(set(self.db),{'M'})
        r=dispatch('create_or_update_material',{'material_name':'new','metallic':.8},BridgeContext()); self.assertTrue(r['created']); self.assertEqual(self.db['new'].node_tree.nodes[0].inputs['Metallic'].value,.8)
    def test_no_shader_or_disabled(self):
        self.m.node_tree.nodes[0].bl_idname='ShaderNodeEmission'; self.rejected(roughness=.8)
        self.m.use_nodes=False; self.rejected(roughness=.8); self.assertFalse(self.m.use_nodes)
