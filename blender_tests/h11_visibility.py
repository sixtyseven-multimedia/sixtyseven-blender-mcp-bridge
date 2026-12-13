"""Carrier visibility must reach the renderable objects, including after reload."""
from pathlib import Path
import sys
import bpy

sys.path.insert(0,str(Path(__file__).parent))
from h11_test import (s, reset, edit, axis, box, call, fails, rev, oracle, channel)


def ref(o):
    return dict(name=o.name, expected_object_revision=call("get_object",name=o.name,modifiers="summary")["object_revision"])


def attach(o):
    return dict(type="attach",carrier="Child",object=ref(o))


def detach(o):
    return dict(type="detach",object=ref(o))


def flags(f, o):
    s.frame_set(f)
    value = (o.hide_render,o.hide_viewport)
    s.frame_set(1)
    return value


reset()
cube = box("Part",(0,0,0),(1,1,1))
text = bpy.data.objects.new("Label",bpy.data.curves.new("Label","FONT"))
curve = bpy.data.objects.new("Stroke",bpy.data.curves.new("Stroke","CURVE"))
for o in (text,curve):
    s.collection.objects.link(o)
curve.hide_render = True
bpy.context.view_layer.update()
edit(axis("Parent"),axis("Child",parent="Parent"),attach(cube))
switch = channel("Parent","visible",(1,1,"constant"),(30,0,"constant"),(50,1,"constant"))
before = rev(),len(bpy.data.actions)
edit(switch,dry=True)
assert (rev(),len(bpy.data.actions)) == before and not cube.animation_data
edit(switch)
assert flags(30,cube) == (True,True), "Parent hidden, renderable child still visible"
edit(attach(text),attach(curve))
assert flags(30,text) == flags(30,curve) == (True,True)
assert flags(1,curve) == (True,False)
edit(channel("Child","visible",(1,1,"constant"),(10,0,"constant"),(20,1,"constant")))
assert flags(10,cube) == (True,True) and flags(20,cube) == (False,False)
assert flags(30,cube) == (True,True) and flags(50,cube) == (False,False)
oracle("Visibility")
assert call("analyze_geometry",name="Part",evaluated=True)["evaluation_revision"]
measure = lambda: call("measure",queries=[dict(id="bounds1",type="bounds",targets=["Part"],geometry="evaluated")])["results"][0]
assert measure()["ok"]
s.frame_set(30)
assert not measure()["ok"]
s.frame_set(1)
from blender_chatgpt_bridge.operations import animation_links
from unittest.mock import patch
from blender_chatgpt_bridge.protocol import BridgeError
before = rev(),len(bpy.data.actions)
with patch.object(animation_links,"refresh",side_effect=BridgeError("OPERATION_ABORTED","Injected after sync")):
    fails("OPERATION_ABORTED",lambda:edit(detach(cube)))
assert (rev(),len(bpy.data.actions)) == before and flags(30,cube) == (True,True)
before = rev(),len(bpy.data.actions)
edit(detach(cube),dry=True)
assert (rev(),len(bpy.data.actions)) == before and flags(30,cube) == (True,True)
edit(detach(cube))
assert flags(30,cube) == (False,False) and not cube.animation_data
edit(attach(cube))
assert flags(30,cube) == (True,True)
remove = lambda name: dict(type="remove_channel",target=name,channel="visible")
edit(remove("Child"))
assert flags(10,cube) == (False,False) and flags(30,cube) == (True,True)
before = rev(),len(bpy.data.actions)
edit(remove("Parent"),dry=True)
assert (rev(),len(bpy.data.actions)) == before and flags(30,cube) == (True,True)
edit(remove("Parent"))
assert flags(30,cube) == flags(30,text) == (False,False)
assert flags(30,curve) == (True,False)
assert all(not o.animation_data for o in (cube,text,curve))
print("Nested visibility, late attach, detach, original per-path state and removal passed")
