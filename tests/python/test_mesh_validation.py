from __future__ import annotations
import sys
import unittest
from pathlib import Path
from uuid import uuid4
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'blender_addon'))
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.validation import validate_operation_args, validate_request_envelope
from blender_chatgpt_bridge.dispatcher import is_mutating

BASE = {'name':'Cube', 'new_name':'Variant', 'expected_revision':'a'*64}
CREATE = {'name':'Triangle','vertices':[[0,0,0],[1,0,0],[0,1,0]],'faces':[[0,1,2]]}
ALL = {'mode':'all'}

class MeshValidationTests(unittest.TestCase):
    def reject(self, op, args):
        with self.assertRaises(BridgeError) as ctx:
            validate_operation_args(op,args)
        self.assertEqual(ctx.exception.code,'VALIDATION_ERROR')
    def test_registration_and_read_write_flags(self):
        for op, args in [('get_mesh', {'name':'Cube'}), ('create_mesh', CREATE), ('edit_mesh', {**BASE,'operation':'bevel','selection':ALL,'offset':0.1}), ('set_shading',{**BASE,'mode':'smooth'})]:
            self.assertEqual(validate_request_envelope({'request_id':str(uuid4()),'operation':op,'args':args})[1],op)
            self.assertEqual(is_mutating(op),op!='get_mesh')
    def test_create_valid(self):
        self.assertEqual(validate_operation_args('create_mesh',CREATE)['faces'],[[0,1,2]])
    def test_create_negative(self):
        for bad in ({'faces':[[0,1,3]]},{'faces':[[0,1,1]]},{'faces':[[0,1,2],[2,1,0]]}, {'edges':[[0,1],[1,0]]}, {'vertices':[[True,0,0]]}, {'vertices':[[float('nan'),0,0]]}, {'name':'ä'*32}, {'code':'print(1)'}, {'vertices':[[0,0,0]]*262145}):
            with self.subTest(bad=str(bad)[:80]): self.reject('create_mesh',{**CREATE,**bad})
    def test_read_bounds(self):
        self.assertEqual(validate_operation_args('get_mesh',{'name':'Cube'})['limit'],128)
        for bad in ({'limit':4097},{'offset':-1},{'domain':'normals'},{'offset':True}):
            with self.subTest(bad=bad): self.reject('get_mesh',{'name':'Cube',**bad})
    def test_all_edit_operations_valid(self):
        cases={'translate':{'delta':[1,0,0]},'bevel':{'offset':0.1},'subdivide':{'cuts':2},'extrude':{'delta':[0,0,1]},'inset':{'thickness':0.1},'smooth':{},'recalculate_normals':{},'bisect':{'plane_point':[0,0,0],'plane_normal':[1,0,0]}}
        for op,fields in cases.items():
            with self.subTest(op=op):
                self.assertEqual(validate_operation_args('edit_mesh',{**BASE,'operation':op,**fields,**({'selection':ALL} if op not in {'bisect','recalculate_normals'} else {})})['operation'],op)
    def test_edit_negative(self):
        good={**BASE,'operation':'bevel','selection':ALL,'offset':0.1}
        for bad in ({'expected_revision':'no'},{'new_name':'Cube'},{'selection':{'mode':'indices','indices':[1,1]}},{'selection':{'mode':'indices','indices':[]}},{'selection':{'mode':'all','indices':[0]}},{'selection':{'mode':'all','predicate':'python'}},{'offset':0},{'segments':5},{'cuts':1},{'operation':[]},{'operation':'execute_python'},{'new_name':'ä'*32}):
            with self.subTest(bad=bad): self.reject('edit_mesh',{**good,**bad})
        self.reject('edit_mesh',{**BASE,'operation':'translate','selection':ALL,'delta':[0,0,0]})
        self.reject('edit_mesh',{**BASE,'operation':'bisect','plane_point':[0,0,0],'plane_normal':[0,0,0]})
        self.reject('edit_mesh',{**BASE,'operation':'recalculate_normals','selection':ALL})
    def test_shading(self):
        self.assertEqual(validate_operation_args('set_shading',{**BASE,'mode':'smooth'})['mode'],'smooth')
        self.reject('set_shading',{**BASE,'mode':'auto'})
        self.reject('set_shading',{**BASE,'mode':'flat','new_name':'Cube'})

if __name__=='__main__': unittest.main()
