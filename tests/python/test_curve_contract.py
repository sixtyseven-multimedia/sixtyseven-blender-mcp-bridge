import sys, unittest
from pathlib import Path
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'blender_addon'))
from blender_chatgpt_bridge.validation import validate_request_envelope
from blender_chatgpt_bridge.dispatcher import is_mutating, OPERATIONS
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.operations.curves import loft_geometry
BASE={'name':'Path','new_name':'New','expected_revision':'a'*64}
DEF={'kind':'bezier','points':[{'co':[0,0,0]},{'co':[0,0,1]}]}
ROWS=[[[0,0,0],[1,0,0],[1,1,0]],[[0,0,1],[1,0,1],[1,1,1]]]
CASES={'create_curve':{'name':'Path',**DEF},'get_curve':{'name':'Path'},'edit_curve':{**BASE,**DEF},'sweep_profile':{**BASE,'radius':.1},'loft_profiles':{'name':'Loft','profiles':ROWS},'convert_to_mesh':BASE}
def validate(op,args): return validate_request_envelope({'request_id':str(uuid4()),'operation':op,'args':args})[2]
class TestCurveContract(unittest.TestCase):
    def test_registered(self):
        self.assertEqual(len(OPERATIONS), 74)
        for op,a in CASES.items():
            with self.subTest(op=op):
                self.assertTrue(validate(op,a)); self.assertEqual(is_mutating(op),op!='get_curve')
    def test_defaults(self):
        a=validate('create_curve',CASES['create_curve']); self.assertEqual(a['points'][0]['radius'],1); self.assertEqual(a['resolution'],12)
    def test_rejections(self):
        negatives=[('create_curve',{'kind':'bad'}),('create_curve',{'cyclic':True}),('create_curve',{'points':[{'co':[0,0,0]}]*2}),('create_curve',{'points':[{'co':[0,0,0],'weight':2},{'co':[1,0,0]}]}),('create_curve',{'resolution':33}),('create_curve',{'name':'Ã¤'*32}),('create_curve',{'points':[{'co':[True,0,0]},{'co':[0,0,1]}]}),('edit_curve',{'expected_revision':'bad'}),('edit_curve',{'new_name':'Path'}),('sweep_profile',{'radius':0}),('sweep_profile',{'bevel_resolution':5}),('loft_profiles',{'profiles':[ROWS[0],ROWS[1][:2]]}),('convert_to_mesh',{'code':'anything'})]
        for op,extra in negatives:
            with self.subTest(op=op,extra=extra), self.assertRaises(BridgeError) as cm: validate(op,{**CASES[op],**extra})
            self.assertEqual(cm.exception.code,'VALIDATION_ERROR')
    def test_loft_geometry(self):
        v,f=loft_geometry(ROWS,False); self.assertEqual(v,ROWS[0]+ROWS[1]); self.assertEqual(f,[[0,1,4,3],[1,2,5,4]])
        self.assertEqual(loft_geometry(ROWS,True)[1][-1],[2,0,3,5])
