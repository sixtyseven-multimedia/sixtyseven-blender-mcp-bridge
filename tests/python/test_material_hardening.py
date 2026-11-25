import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
import test_material_inspection as fixture
from test_material_inspection import mi, BridgeError

class Hardening(unittest.TestCase):
    setUp = fixture.InspectionTests.setUp
    call = fixture.InspectionTests.call
    def test_independent_inventory(self):
        self.assertEqual(self.call('list_materials')['items'], [
            dict(name='A',users=0,fake_user=True,use_nodes=False,node_count=0,shader_types=[]),
            dict(name='B',users=1,fake_user=False,use_nodes=True,node_count=2,shader_types=['ShaderNodeBsdfPrincipled','ShaderNodeEmission'])])
        for offset in range(4):
            p=self.call('list_materials',offset=offset,limit=1)
            self.assertEqual(p['total'],2)
            self.assertEqual(p['offset'],offset)
            self.assertEqual([x['name'] for x in p['items']],['A','B'][offset:offset+1])
            self.assertEqual(p['next_offset'],1 if offset==0 else None)
    def test_read_does_not_mutate(self):
        import copy
        before=copy.deepcopy(list(self.db))
        for op,args in [('list_materials',{}),('get_material',{'material_name':'B'}),('get_material_graph',{'material_name':'B'})]:
            self.call(op,**args)
            self.assertEqual(list(self.db),before)
    def test_revision_scope(self):
        def rev(): return self.call('get_material',material_name='B')['revision']
        for obj,key,value in [(self.material,'diffuse_color',[0,1,0,1]),(self.node,'name','Another'),(self.socket,'is_linked',True),(self.socket,'default_value',[.2,.3,.4,1])]:
            old=rev(); self.assertRegex(old,r'^[0-9a-f]{64}$'); setattr(obj,key,value)
            self.assertNotEqual(old,rev()); self.assertEqual(rev(),rev())
        old=rev(); self.material.node_tree.nodes.reverse(); self.assertEqual(old,rev())
        self.assertEqual(old,self.call('get_material_graph',material_name='B')['revision'])
    def test_exact_bounds(self):
        self.material.node_tree.nodes=[self.node]*256
        self.call('get_material',material_name='B')
        self.material.node_tree.nodes.append(self.node)
        with self.assertRaises(BridgeError) as e: self.call('get_material',material_name='B')
        self.assertEqual(e.exception.code,'VALIDATION_ERROR')
        self.assertIn('graph inspection limit',str(e.exception))
