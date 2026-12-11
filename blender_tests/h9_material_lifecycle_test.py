"""Exercise material lifecycle through the dispatcher on disposable Blender data."""
import sys
import uuid
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations.material_lifecycle import revision
from blender_chatgpt_bridge.protocol import BridgeError

session = str(uuid.uuid4())

def manage(action, **args):
    return dispatch("manage_materials", {"action": action, "operation_id": uuid.uuid4().hex,
                                         "expected_session_id": session, **args}, BridgeContext())

created = manage("create_empty", material_name="WP6 Material")
material = bpy.data.materials["WP6 Material"]
assert created["created"] and created["graph_revision"] == revision(material)
group = bpy.data.node_groups.new("WP6 Group","ShaderNodeTree")
node = material.node_tree.nodes.new("ShaderNodeGroup")
node.node_tree = group
changed = manage("set_settings", material_name=material.name, expected_revision=revision(material),
                 settings={"thickness_mode":"SLAB", "viewport_color":[0.125,0.25,0.5,1]})
assert changed["changed"] and material.thickness_mode == "SLAB"
clone = manage("duplicate", source_name=material.name, new_name="WP6 Copy", expected_revision=changed["graph_revision"], deep=True)
copied = bpy.data.materials["WP6 Copy"]
assert copied.node_tree.nodes[node.name].node_tree != group
renamed = manage("rename", material_name=copied.name, new_name="WP6 Renamed", expected_revision=clone["graph_revision"])
fake = manage("set_fake_user", material_name=copied.name, expected_revision=renamed["graph_revision"], fake_user=True)
assert copied.use_fake_user and fake["changed"]
try:
    manage("delete", material_name=copied.name, expected_revision=fake["graph_revision"])
except BridgeError as error:
    assert error.code == "MATERIAL_IN_USE"
else:
    raise AssertionError("Fake-user material was removed")
released = manage("set_fake_user", material_name=copied.name, expected_revision=fake["graph_revision"], fake_user=False)
targets = [{"material_name": copied.name, "expected_revision": released["graph_revision"]}]
preview = manage("purge_unused", targets=targets)
assert preview["dry_run"] and bpy.data.materials.get("WP6 Renamed") is not None
result = manage("purge_unused", targets=targets, dry_run=False)
assert result["changed"] and bpy.data.materials.get("WP6 Renamed") is None
manage("delete", material_name=material.name, expected_revision=revision(material))
assert bpy.data.materials.get("WP6 Material") is None
print("PASS: create, deep duplicate, settings, rename, fake-user protection, dry run and explicit purge")
