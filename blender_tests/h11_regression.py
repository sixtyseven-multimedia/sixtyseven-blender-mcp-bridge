"""Independent reproductions of the five H11 review findings."""
from pathlib import Path
import sys
import unittest
from uuid import uuid4

import bpy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

s = bpy.context.scene


def call(kind, **args):
    return dispatch(kind,args,BridgeContext())


def edit(*ops, dry=False):
    return call("edit_animation", operation_id=uuid4().hex, expected_session_id=str(uuid4()),
                expected_animation_revision=call("get_animation")["animation_revision"], ops=list(ops), validate_only=dry)


def axis(name):
    return dict(type="create_carrier", name=name, location=[0,0,0])


class Review(unittest.TestCase):
    def setUp(self):
        for o in list(s.objects):
            bpy.data.objects.remove(o,do_unlink=True)
        s.frame_set(s.frame_start)
        self.cam = bpy.data.objects.new("Camera",bpy.data.cameras.new("Camera"))
        s.collection.objects.link(self.cam)

    def rejected(self,code,fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code,code)

    def test_rest(self):
        s.frame_set(170)
        call("set_transform",name="Camera",location=[1,2,3])
        self.assertEqual(s.frame_current,170)
        edit(axis("A"),dry=True)
        self.assertEqual(s.frame_current,170)
        edit(axis("A"), dict(type="set_channel",target="A",channel="rotation.z",keys=[dict(frame=1,value=0)]))
        s.frame_set(170)
        self.rejected("NOT_AT_REST_FRAME",lambda:call("set_transform",name="Camera",location=[0,0,0]))
        edit(dict(type="return_to_rest"),dry=True)
        self.assertEqual(s.frame_current,170)
        edit(dict(type="return_to_rest"))
        self.assertEqual(s.frame_current,s.frame_start)

    def test_rename(self):
        edit(axis("A"),axis("B"),dict(type="handover",carrier="A",to="B",frame=10))
        for name in ("A","B"):
            self.rejected("REFERENCED_BY_ANIMATION",lambda:call("rename_object",current_name=name,new_name="Other"))
        s.objects["B"].name="Manual"
        row=call("get_animation",targets=["A"])["objects"][0]
        self.assertTrue(row["foreign"])
        edit(axis("StillWorks"))
        s.objects["Manual"].name = "B"
        s.objects["A"].constraints.new("LIMIT_LOCATION")
        self.assertTrue(call("get_animation",targets=["A"])["objects"][0]["foreign"])
        s.objects["A"].constraints.clear()
        self.assertTrue(call("get_animation",targets=["A"])["objects"][0]["foreign"])

    def test_undo(self):
        edit(axis("A"),axis("B"),dict(type="handover",carrier="A",to="B",frame=10),
             dict(type="look_at",camera="Camera",target="B"))
        ops=[dict(type="remove_look_at",camera="Camera"),dict(type="remove_handover",carrier="A")]
        before=call("get_animation")
        edit(*ops,dry=True)
        self.assertEqual(before,call("get_animation"))
        edit(*ops)
        self.assertFalse(self.cam.constraints)
        self.assertFalse(s.objects["A"].constraints)
        edit(dict(type="delete_carrier",name="A"))
        call("set_transform",name="Camera",location=[0,0,1])

    def test_camera(self):
        edit(dict(type="set_channel",target="Camera",channel="location.x",keys=[dict(frame=1,value=0)]))
        self.rejected("ANIMATED_CHANNEL",lambda:call("create_or_update_camera",camera_name="Camera",location=[7,0,0]))

    def test_deletion(self):
        edit(axis("B"),dict(type="look_at",camera="Camera",target="B"))
        self.rejected("REFERENCED_BY_ANIMATION",lambda:call("delete_objects",names=["B"]))
        self.cam.keyframe_insert("location",frame=1)
        self.cam.constraints.new("LIMIT_LOCATION")
        call("delete_objects",names=["Camera"])
        self.assertNotIn("Camera",s.objects)


result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Review))
assert result.wasSuccessful()
