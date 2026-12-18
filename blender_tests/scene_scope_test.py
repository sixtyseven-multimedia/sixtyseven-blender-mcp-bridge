"""Active-scene boundary (audit R02): object tools never reach into other scenes.

Headless: blender -b --factory-startup --python blender_tests/scene_scope_test.py
"""
import sys
import tempfile
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch  # noqa: E402
from blender_chatgpt_bridge.protocol import BridgeError  # noqa: E402

tmp = tempfile.TemporaryDirectory()
ctx = BridgeContext(tmp.name, tmp.name)
checks = []


def call(op, **kw):
    return dispatch(op, kw, ctx)


def ok(cond, label):
    if not cond:
        raise AssertionError(label)
    checks.append(label)


def rejects(code, op, **kw):
    try:
        call(op, **kw)
    except BridgeError as error:
        ok(error.code == code, f"{op} {sorted(kw)[:1]} -> {code} (got {error.code})")
        return error
    raise AssertionError(f"{op} {kw} was accepted, expected {code}")


def snapshot():
    return {
        "scenes": {s.name: sorted(o.name for o in s.objects) for s in bpy.data.scenes},
        "objects": sorted(o.name for o in bpy.data.objects),
        "xf": {o.name: (tuple(o.location), tuple(o.rotation_euler), tuple(o.scale), o.hide_viewport, o.hide_render,
                        len(o.modifiers), o.data.name if o.data else None) for o in bpy.data.objects},
        "slots": {o.name: [m.name if m else None for m in o.data.materials] for o in bpy.data.objects
                  if o.type == "MESH"},
    }


active = bpy.context.scene
other = bpy.data.scenes.new("Other")
bpy.data.materials.new("Mat")
cube = bpy.data.objects["Cube"]

only_other = cube.copy()
only_other.name = "OnlyOther"
only_other.data = cube.data.copy()
other.collection.objects.link(only_other)

shared = cube.copy()
shared.name = "Shared"
shared.data = cube.data.copy()
active.collection.objects.link(shared)
other.collection.objects.link(shared)

# Same mesh data used by an active-scene object and by an object that only lives in Other.
linked_a = cube.copy()
linked_a.name = "LinkedA"
linked_a.data = cube.data.copy()
active.collection.objects.link(linked_a)
linked_b = linked_a.copy()
linked_b.name = "LinkedB"
other.collection.objects.link(linked_b)
ok(linked_a.data is linked_b.data, "fixture: LinkedA/LinkedB share mesh data")

light_data = bpy.data.lights.new("L", "POINT")
shared_light = bpy.data.objects.new("SharedLight", light_data)
active.collection.objects.link(shared_light)
other_light = bpy.data.objects.new("OtherLight", light_data)
other.collection.objects.link(other_light)

# Nested collection and hidden object inside the active scene must keep working.
nested = bpy.data.collections.new("Nested")
inner = bpy.data.collections.new("Inner")
active.collection.children.link(nested)
nested.children.link(inner)
deep = bpy.data.objects.new("Deep", None)
inner.objects.link(deep)
hidden = bpy.data.objects.new("HiddenEmpty", None)
active.collection.objects.link(hidden)
hidden.hide_viewport = True

# --- negative: object exists only in the other scene ---------------------------------
before = snapshot()
for op, kw in (
    ("get_object", dict(name="OnlyOther")),
    ("set_transform", dict(name="OnlyOther", location=[5, 4, 3])),
    ("set_visibility", dict(name="OnlyOther", hide_viewport=True)),
    ("rename_object", dict(current_name="OnlyOther", new_name="Renamed")),
    ("delete_objects", dict(names=["OnlyOther"])),
    ("add_modifier", dict(object_name="OnlyOther", modifier_type="bevel")),
    ("duplicate_object", dict(source_name="OnlyOther", new_name="Dup")),
    ("assign_material", dict(object_name="OnlyOther", material_name="Mat")),
):
    error = rejects("OBJECT_NOT_FOUND", op, **kw)
    ok("active scene" in error.message, f"{op}: message names the active scene")
    ok(snapshot() == before, f"{op}: state unchanged after rejection")

# --- negative: shared object is never mutated or deleted --------------------------------
before = snapshot()
for op, kw in (
    ("set_transform", dict(name="Shared", location=[9, 9, 9])),
    ("set_visibility", dict(name="Shared", hide_render=True)),
    ("rename_object", dict(current_name="Shared", new_name="Renamed")),
    ("delete_objects", dict(names=["Shared"])),
    ("add_modifier", dict(object_name="Shared", modifier_type="bevel")),
    ("assign_material", dict(object_name="Shared", material_name="Mat")),
):
    error = rejects("OBJECT_SHARED_ACROSS_SCENES", op, **kw)
    ok(error.details and error.details["other_scenes"] == ["Other"], f"{op}: names the other scene")
    ok(snapshot() == before, f"{op}: shared object untouched")
ok("Shared" in [o.name for o in other.objects] and "Shared" in [o.name for o in active.objects],
   "shared object still in both scenes")

# --- negative: shared object *data* ----------------------------------------------------
before = snapshot()
rejects("OBJECT_SHARED_ACROSS_SCENES", "assign_material", object_name="LinkedA", material_name="Mat")
rejects("OBJECT_SHARED_ACROSS_SCENES", "update_light", name="SharedLight", energy=500.0)
ok(snapshot() == before, "shared data untouched")

# --- safety net: newer tools that resolve through scene.objects are covered as well -------------
before = snapshot()
rejects("OBJECT_SHARED_ACROSS_SCENES", "set_shading", name="Shared", new_name="Shared2", mode="smooth",
        expected_revision="0" * 64)
ok(snapshot() == before, "set_shading on a shared object: untouched")

# --- batch is atomic ---------------------------------------------------------------------
before = snapshot()
rejects("OBJECT_NOT_FOUND", "delete_objects", names=["LinkedA", "OnlyOther"])
rejects("OBJECT_SHARED_ACROSS_SCENES", "delete_objects", names=["LinkedA", "Shared"])
ok(snapshot() == before, "mixed delete batch: nothing removed")

# --- positive: objects in the active scene keep working ---------------------------------
call("set_transform", name="Deep", location=[1, 2, 3])
ok(tuple(deep.location) == (1.0, 2.0, 3.0), "nested collection object transforms")
call("set_visibility", name="HiddenEmpty", hide_render=True)
ok(hidden.hide_render, "hidden object in active scene is addressable")
call("set_transform", name="LinkedA", location=[0, 0, 1])
call("rename_object", current_name="Deep", new_name="Deeper")
ok(bpy.data.objects.get("Deeper") is not None, "rename works in the active scene")
call("add_modifier", object_name="LinkedA", modifier_type="bevel")
call("remove_modifier", object_name="LinkedA", modifier_name="bevel")
call("duplicate_object", source_name="LinkedA", new_name="LinkedC")
ok(bpy.data.objects["LinkedC"].users_scene == (active,), "duplicate lands only in the active scene")
call("delete_objects", names=["Deeper", "LinkedC"])
ok(bpy.data.objects.get("Deeper") is None and bpy.data.objects.get("LinkedC") is None, "delete in active scene works")
ok(bpy.data.objects.get("OnlyOther") is not None and "OnlyOther" in [o.name for o in other.objects],
   "other scene object survived all calls")

# edit_animation changes keyframes through a carrier: an Empty linked into two scenes must be
# refused for every animation edit and must stay untouched (audit 846 finding).
empty = bpy.data.objects.new("SharedEmpty", None)
active.collection.objects.link(empty)
other.collection.objects.link(empty)
SESSION = str(__import__("uuid").uuid4())
revision = call("get_animation")["animation_revision"]
before = (tuple(empty.location), empty.animation_data is None)
rejects("OBJECT_SHARED_ACROSS_SCENES", "edit_animation", operation_id="a" * 32, expected_session_id=SESSION, expected_animation_revision=revision, validate_only=False,
        ops=[{"type": "set_channel", "target": "SharedEmpty", "channel": "location.x",
              "keys": [{"frame": 1, "value": 2, "ease": "linear"}, {"frame": 20, "value": 7, "ease": "linear"}]}])
rejects("OBJECT_SHARED_ACROSS_SCENES", "edit_animation", operation_id="a" * 32, expected_session_id=SESSION, expected_animation_revision=revision, validate_only=True,
        ops=[{"type": "set_channel", "target": "SharedEmpty", "channel": "location.x",
              "keys": [{"frame": 1, "value": 2, "ease": "linear"}, {"frame": 20, "value": 7, "ease": "linear"}]}])
ok((tuple(empty.location), empty.animation_data is None) == before, "shared empty has no animation after rejected edits")
ok(call("get_animation")["animation_revision"] == revision, "rejected animation edits leave the revision unchanged")
local = bpy.data.objects.new("LocalEmpty", None)
active.collection.objects.link(local)
revision = call("get_animation")["animation_revision"]
call("edit_animation", operation_id="a" * 32, expected_session_id=SESSION, expected_animation_revision=revision, validate_only=False,
     ops=[{"type": "set_channel", "target": "LocalEmpty", "channel": "location.x",
           "keys": [{"frame": 1, "value": 2, "ease": "linear"}, {"frame": 20, "value": 7, "ease": "linear"}]}])
ok(local.animation_data is not None and local.animation_data.action is not None, "unshared empty can still be animated")

# The "switch the active scene" case needs a window and is covered in the interactive
# Blender check; headless there is no window to switch.

print(f"scene_scope_test: {len(checks)} checks passed")
tmp.cleanup()
