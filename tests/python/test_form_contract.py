import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'blender_addon'))
from blender_chatgpt_bridge.form_validation import validate_form_args
from blender_chatgpt_bridge.validation import OPERATION_NAMES
from blender_chatgpt_bridge.dispatcher import OPERATIONS
from blender_chatgpt_bridge.protocol import BridgeError
SWEEP=dict(name='Sweep',path=[[0,0,0],[1,0,0]],profile=[[0,0],[1,0],[0,1]])
BOOL=dict(name='A',operand_name='B',new_name='C',expected_revision='a'*64,operand_revision='b'*64,operation='difference')
class FormContract(unittest.TestCase):
 def test_registry(self):
  self.assertEqual(set(OPERATIONS),OPERATION_NAMES);self.assertEqual(len(OPERATIONS), 67)
 def test_positive(self):
  self.assertTrue(validate_form_args('sweep_custom_profile',SWEEP)['closed_profile']); self.assertEqual(validate_form_args('boolean',BOOL)['operation'],'difference');self.assertEqual(validate_form_args('evaluate_mesh',{'name':'A'})['limit'],128);self.assertFalse(validate_form_args('analyze_geometry',{'name':'A'})['evaluated'])
 def test_negative(self):
  for op,base,bads in [('sweep_custom_profile',SWEEP,[{'path':[[0,0,0]]*2},{'profile':[[0,0]]*3},{'closed_profile':False,'caps':True},{'profile':[[0,0],[1,0]]},{'code':'x'},{'name':'Ã¤'*32}]),('boolean',BOOL,[{'operand_name':'A'},{'expected_revision':'bad'},{'operation':'xor'},{'new_name':'A'}]),('evaluate_mesh',{'name':'A'},[{'limit':4097},{'domain':'bad'}]),('analyze_geometry',{'name':'A'},[{'evaluated':1}])]:
   for bad in bads:
    with self.subTest(op=op,bad=bad),self.assertRaises(BridgeError):validate_form_args(op,{**base,**bad})
