import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'blender_addon'))
from blender_chatgpt_bridge.dispatcher import dispatch, BridgeContext, is_mutating
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.operations import material_inspection as mi

class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.socket = NS(name='Base Color', identifier='Base Color', type='RGBA', is_linked=False, default_value=[.1,.2,.3,1.])
        self.node = NS(name='Renamed', bl_idname='ShaderNodeBsdfPrincipled', inputs=[self.socket], outputs=[])
        self.other = NS(name='Principled BSDF', bl_idname='ShaderNodeEmission', inputs=[], outputs=[])
        self.material = NS(name='B', users=1, use_fake_user=False, use_nodes=True, diffuse_color=[1.,0.,0.,1.], node_tree=NS(nodes=[self.node,self.other],links=[]))
        self.empty = NS(name='A', users=0, use_fake_user=True, use_nodes=False, diffuse_color=[0.,0.,0.,1.], node_tree=None)
        class Materials(list):
            def get(self, name): return next((m for m in self if m.name == name), None)
        self.db = Materials([self.material,self.empty])
        self.p = patch.object(mi,'_bpy',return_value=NS(data=NS(materials=self.db)))
        self.p.start(); self.addCleanup(self.p.stop)
    def call(self, op, **args): return dispatch(op,args,BridgeContext())
    def test_list(self):
        a=self.call('list_materials',limit=1); b=self.call('list_materials',offset=a['next_offset'],limit=1)
        self.assertEqual((a['total'],a['items'][0]['name'],b['items'][0]['name'],b['next_offset']),(2,'A','B',None))
        self.assertEqual(self.call('list_materials',offset=99)['items'],[])
    def test_readback(self):
        a=self.call('get_material',material_name='B'); b=self.call('get_material',material_name='B')
        self.assertEqual(a,b); self.assertEqual(a['principled']['total'],1)
        self.assertEqual(a['principled']['items'][0]['name'],'Renamed')
        self.assertEqual(a['principled']['items'][0]['inputs'][0]['default_value'],[.1,.2,.3,1.])
        self.assertEqual(a['settings']['diffuse_color'],[1.,0.,0.,1.])
        self.socket.default_value[0]=.4
        self.assertNotEqual(a['revision'],self.call('get_material',material_name='B')['revision'])
        self.assertEqual(self.call('get_material',material_name='A')['principled']['total'],0)
    def test_graph(self):
        a=self.call('get_material_graph',material_name='B',limit=1)
        b=self.call('get_material_graph',material_name='B',limit=1,offset=a['next_offset'])
        self.assertEqual([a['items'][0]['name'],b['items'][0]['name']],['Principled BSDF','Renamed'])
        self.assertEqual(a['revision'],b['revision'])
        self.assertEqual(self.call('get_material_graph',material_name='B',domain='links')['total'],0)
        self.socket.is_linked=True
        self.material.node_tree.links.append(NS(from_node=self.other,from_socket=NS(identifier='Emission'),to_node=self.node,to_socket=self.socket,is_valid=True,is_muted=False))
        c=self.call('get_material_graph',material_name='B',domain='links')
        self.assertEqual(len(c['items']),1); self.assertEqual(c['items'][0]['to_socket'],'Base Color'); self.assertNotEqual(a['revision'],c['revision'])
        self.assertTrue(self.call('get_material',material_name='B')['principled']['items'][0]['inputs'][0]['linked'])
    def test_rejections(self):
        for op,args in [('list_materials',{'limit':0}),('list_materials',{'offset':True}),('list_materials',{'limit':None}),('list_materials',{'extra':1}),('get_material',{}),('get_material_graph',{'material_name':'B','domain':[]}),('get_material_graph',{'material_name':'B','domain':'bad'})]:
            with self.subTest(op=op,args=args),self.assertRaises(BridgeError) as e: self.call(op,**args)
            self.assertEqual(e.exception.code,'VALIDATION_ERROR')
        with self.assertRaises(BridgeError) as e: self.call('get_material',material_name='missing')
        self.assertEqual(e.exception.code,'MATERIAL_NOT_FOUND')
        for op in ('list_materials','get_material','get_material_graph'): self.assertFalse(is_mutating(op))
        self.material.node_tree.nodes *= 129
        with self.assertRaises(BridgeError): self.call('get_material',material_name='B')
