"""Indirect write targets obey the scene boundary (audit 849: inheritance, handover, controls,
collections, shared data, references, lights, restore tokens, and the argument filter)."""
import sys
import tempfile
import uuid
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch  # noqa: E402
from blender_chatgpt_bridge.protocol import BridgeError  # noqa: E402
from blender_chatgpt_bridge.revision import object_revision  # noqa: E402

tmp = tempfile.TemporaryDirectory()
ctx = BridgeContext(tmp.name, tmp.name)
checks = []


def call(op, bind=False, **kw):
    if bind:
        kw.update(operation_id=uuid.uuid4().hex, expected_session_id=str(uuid.uuid4()))
    return dispatch(op, kw, ctx)


def ok(cond, label):
    if not cond:
        raise AssertionError(label)
    checks.append(label)


def refused(label, op, bind=False, code="OBJECT_SHARED_ACROSS_SCENES", **kw):
    try:
        call(op, bind, **kw)
    except BridgeError as error:
        ok(error.code == code, f"{label}: {code} (got {error.code})")
        return
    raise AssertionError(f"{label}: accepted")


def animation(ops, dry=False):
    return call("edit_animation", True, expected_animation_revision=call("get_animation")["animation_revision"],
                ops=ops, validate_only=dry)


a = bpy.context.scene
b = bpy.data.scenes.new("Inactive")
cube = a.objects["Cube"]

# 1. Inherited visibility: a child shared with another scene is never keyed through its parent.
parent = bpy.data.objects.new("Parent", None)
parent.rotation_mode = "XYZ"
a.collection.objects.link(parent)
child = cube.copy()
child.name = "SharedChild"
a.collection.objects.link(child)
b.collection.objects.link(child)
child.parent = parent
bpy.context.view_layer.update()
rev = call("get_animation")["animation_revision"]
keys = [{"frame": 1, "value": 1, "ease": "constant"}, {"frame": 30, "value": 0, "ease": "constant"}]
for dry in (True, False):
    refused(f"inherited visibility (validate_only={dry})", "edit_animation", True, expected_animation_revision=rev,
            validate_only=dry, ops=[{"type": "set_channel", "target": "Parent", "channel": "visible", "keys": keys}])
ok(child.animation_data is None and call("get_animation")["animation_revision"] == rev,
   "shared child has no animation and the revision is unchanged")
ok(not child.hide_render and not child.hide_viewport, "shared child visibility untouched")

# 2. Handover refresh: the shared part's constraint inverse matrix is never rewritten.
animation([{"type": "create_carrier", "name": n, "location": [0, 0, 0]} for n in ("Hand", "Part")]
          + [{"type": "handover", "carrier": "Part", "to": "Hand", "frame": 10}])
part = a.objects["Part"]
b.collection.objects.link(part)
before = list(part.constraints[0].inverse_matrix.translation)
refused("handover refresh of a shared part", "edit_animation", True,
        expected_animation_revision=call("get_animation")["animation_revision"], validate_only=False,
        ops=[{"type": "set_channel", "target": "Hand", "channel": "location.x",
              "keys": [{"frame": 1, "value": 0, "ease": "linear"}, {"frame": 10, "value": 3, "ease": "linear"}]}])
ok(list(part.constraints[0].inverse_matrix.translation) == before, "shared part constraint is unchanged")

# 3. Controls on objects: only objects of the active scene that no other scene shares.
only_b = cube.copy()
only_b.name = "OnlyB"
b.collection.objects.link(only_b)
shared = bpy.data.objects.new("SharedDial", None)
a.collection.objects.link(shared)
b.collection.objects.link(shared)
for o in (cube, only_b, shared):
    o["Dial"] = 0.25
    o.id_properties_ui("Dial").update(min=0.0, max=1.0, default=0.0, description="Dial")
rows = call("scene_controls", action="list", limit=100)["controls"]


def control(o):
    return next((x for x in rows if x["id_name"] == o.name and x["label"] == "Dial"), None)


for o in (only_b, shared):
    x = control(o)
    if x is None:
        ok(True, f"control of {o.name} is not even offered")
        continue
    try:
        call("scene_controls", True, action="set",
             changes=[{"control_id": x["control_id"], "expected_revision": x["revision"], "value": 0.75}])
    except BridgeError as error:
        ok(error.code in ("OBJECT_SHARED_ACROSS_SCENES", "OBJECT_NOT_FOUND"), f"control of {o.name} refused ({error.code})")
    ok(o["Dial"] == 0.25, f"control of {o.name} was not written")
x = control(cube)
call("scene_controls", True, action="set",
     changes=[{"control_id": x["control_id"], "expected_revision": x["revision"], "value": 0.75}])
ok(cube["Dial"] == 0.75, "control of a local object still works")

# 4. Collections: creation and organizing reach only collections of the active scene alone.
foreign = bpy.data.collections.new("OnlyB")
b.collection.children.link(foreign)
common = bpy.data.collections.new("Both")
a.collection.children.link(common)
b.collection.children.link(common)
for col in (foreign, common):
    refused(f"create_primitive into {col.name}", "create_primitive", primitive_type="cube", name="New" + col.name,
            collection_name=col.name)
    ok(("New" + col.name) not in bpy.data.objects, f"no object created for {col.name}")
local_col = bpy.data.collections.new("Mine")
a.collection.children.link(local_col)
call("create_primitive", primitive_type="cube", name="InMine", collection_name="Mine")
ok("InMine" in local_col.objects and "InMine" not in b.objects, "local collection still works")
refused("link into a shared collection", "organize_objects", True,
        action={"type": "link_collection", "object": {"name": cube.name, "expected_object_revision": object_revision(cube)},
                "collection": "Both"})
ok(cube.name not in b.objects, "object was not leaked into the other scene")

# 5. allow_shared confirms sharing inside the scene only.
user = cube.copy()
user.name = "MeshUserB"
b.collection.objects.link(user)  # same mesh as Cube, used in another scene
bpy.data.materials.new("New")
base = call("manage_material_slots", action="list", object_name=cube.name)
refused("add_slot allow_shared=true", "manage_material_slots", True, action="add_slot", object_name=cube.name,
        expected_slots_revision=base["slots_revision"], material_name="New", allow_shared=True)
ok([s.name for s in user.material_slots] == [s.name for s in cube.material_slots] and
   "New" not in [s.name for s in user.material_slots], "other scene's material slots are untouched")
uv = call("manage_uv", action="list_layers", object_name=cube.name)
refused("add UV layer allow_shared=true", "manage_uv", True, action="add_layer", object_name=cube.name,
        expected_mesh_revision=uv["mesh_revision"], layer="NewUV", allow_shared=True)
ok("NewUV" not in user.data.uv_layers.keys(), "other scene's UV layers are untouched")

# 6. Deleting an object that another scene points to (modifier target).
holder = cube.copy()
holder.data = cube.data.copy()
holder.name = "HolderB"
b.collection.objects.link(holder)
target = bpy.data.objects.new("BoolTarget", None)
a.collection.objects.link(target)
mod = holder.modifiers.new("ForeignBoolean", "BOOLEAN")
mod.object = cube
refused("delete a modifier target of another scene", "delete_objects", names=[cube.name])
ok(mod.object is cube and cube.name in bpy.data.objects, "target and the other scene's modifier survive")

# 7. Light data and ray-visibility restore.
light = a.objects["Light"]
light.data.type = "SPOT"
b.collection.objects.link(light)
volume = light.data.volume_factor
rev = call("manage_atmosphere", action="get")["revision"]
refused("light_shafts on a shared light", "manage_atmosphere", True, action="light_shafts", light="Light",
        name="Mist", volume_factor=0.25, expected_revision=rev)
ok(light.data.volume_factor == volume, "shared light data untouched")
b.collection.objects.unlink(light)
lamp2 = bpy.data.objects.new("Lamp2", bpy.data.lights.new("Lamp2", "POINT"))
a.collection.objects.link(lamp2)
rev = call("manage_lighting", action="get")["revision"]
token = call("manage_lighting", True, action="set_ray_visibility", targets=["Lamp2"], camera=False,
             expected_revision=rev)["restore_token"]
b.collection.objects.link(lamp2)
rev = call("manage_lighting", action="get")["revision"]
refused("restore ray visibility after sharing", "manage_lighting", True, action="restore_ray_visibility",
        restore_token=token, expected_revision=rev)
ok(lamp2.visible_camera is False, "restore did not write into the shared object")

# 8. The argument filter looks at object references, not at every string.
decoy = bpy.data.objects.new("bevel", None)
a.collection.objects.link(decoy)
b.collection.objects.link(decoy)
plain = bpy.data.objects.new("PlainMesh", bpy.data.meshes.new("PlainMesh"))
a.collection.objects.link(plain)
call("add_modifier", object_name="PlainMesh", modifier_type="bevel")
ok(any(m.type == "BEVEL" for m in plain.modifiers), "a modifier type that equals a shared object name is not mistaken for a reference")
refused("shared object named like a value is still protected as a reference", "set_transform", name="bevel",
        location=[1, 1, 1])

# 9. create_primitive never links into a collection that another scene contains (audit #852 R02),
#    even when that collection is the active layer collection, and leaves the user's choice as it was.
common = bpy.data.collections.new("CommonLayer")
a.collection.children.link(common)
b.collection.children.link(common)
layer = bpy.context.view_layer
layer.update()
layer.active_layer_collection = layer.layer_collection.children[common.name]
for name, extra in (("ImplicitPrim", {}), ("ExplicitPrim", {"collection_name": "LocalOnly"})):
    call("create_primitive", primitive_type="cube", name=name, location=[0, 0, 0], rotation_euler=[0, 0, 0],
         scale=[1, 1, 1], **extra)
    obj = bpy.data.objects[name]
    ok(name in a.objects and name not in b.objects and name not in common.objects,
       f"{name} stays in the active scene only")
    ok(len(obj.users_collection) == 1, f"{name} is linked into exactly one collection")
ok(bpy.data.objects["ExplicitPrim"].users_collection[0].name == "LocalOnly", "explicit target collection is used")
ok(bpy.data.objects["ImplicitPrim"].users_collection[0] == a.collection, "implicit target is the scene root")
ok(layer.active_layer_collection.collection == common, "the user's active layer collection is restored")
refused("a shared target collection is still refused", "create_primitive", primitive_type="cube", name="SharedPrim",
        location=[0, 0, 0], rotation_euler=[0, 0, 0], scale=[1, 1, 1], collection_name="CommonLayer")
ok("SharedPrim" not in bpy.data.objects, "refused primitive leaves no object behind")
layer.active_layer_collection = layer.layer_collection

print(f"scene_scope_indirect_test: {len(checks)} checks passed")
tmp.cleanup()
