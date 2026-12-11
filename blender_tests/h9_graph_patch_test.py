"""Exercise the published shader write operation on disposable Blender data."""
import sys
import uuid
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

session = str(uuid.uuid4())
context = BridgeContext()


def call(operation, **args):
    return dispatch(operation, args, context)


def patch(kind, name, ops, **options):
    return call("edit_material_graph", target_kind=kind, target_name=name, ops=ops,
                operation_id=uuid.uuid4().hex, expected_session_id=session, **options)


name = "H9GraphMaterial"
ops = [
    {"op": "add_node", "node": "Roughness-Control", "type": "ShaderNodeValue",
     "values": [{"socket": "Value", "number": 0.25}]},
    {"op": "link", "from_node": "Roughness-Control", "from_socket": "Value",
     "to_node": "Principled BSDF", "to_socket": "Roughness"},
    {"op": "add_node", "node": "Ramp", "type": "ShaderNodeValToRGB"},
    {"op": "set_ramp", "node": "Ramp", "ramp_elements": [
        {"position": 0, "color": [0, 0, 0, 1]}, {"position": 0.45, "color": [0.2, 0.3, 0.4, 1]},
        {"position": 1, "color": [1, 1, 1, 1]}]},
    {"op": "add_node", "node": "Curve", "type": "ShaderNodeRGBCurve"},
    {"op": "set_curve", "node": "Curve", "curve_points": [{"x": 0, "y": 0}, {"x": 0.5, "y": 0.25}, {"x": 1, "y": 1}]},
]
created = patch("material", name, ops, create_if_missing=True)
assert created["changed"] and created["revision_after"].startswith("g2:")
material = bpy.data.materials[name]
tree = material.node_tree
assert tree.nodes["Roughness-Control"].outputs[0].default_value == 0.25
assert len(tree.nodes["Ramp"].color_ramp.elements) == 3
assert len(tree.nodes["Curve"].mapping.curves[3].points) == 3
before = created["revision_after"]
same = patch("material", name, ops, expected_revision=before)
assert not same["changed"] and same["revision_after"] == before
plan = [{"op": "set_values", "node": "Roughness-Control", "values": [{"socket": "Value", "number": 0.75}]}]
dry = patch("material", name, plan, validate_only=True, expected_revision=before)
assert dry["changed"] and dry["dry_run"] and tree.nodes["Roughness-Control"].outputs[0].default_value == 0.25
try:
    patch("material", name, [*plan, {"op":"link", "from_node":"Roughness-Control","from_socket":"Value",
                                    "to_node":"Material Output","to_socket":"Surface","replace":True}],
          expected_revision=before)
except BridgeError as error:
    assert error.code == "LINK_INVALID", error.code
else:
    raise AssertionError("Invalid patch unexpectedly succeeded")
assert tree.nodes["Roughness-Control"].outputs[0].default_value == 0.25
updated = patch("material", name, plan, expected_revision=before)
assert tree.nodes["Roughness-Control"].outputs[0].default_value == 0.75
assert updated["revision_after"] == dry["revision_after"]
removed = patch("material", name, [{"op":"remove_node","node":"Roughness-Control"}],
                expected_revision=updated["revision_after"])
assert removed["removed_nodes"] == ["Roughness-Control"] and tree.nodes.get("Roughness-Control") is None
group = patch("node_group", "H9GraphGroup", [
    {"op":"set_interface","interface_items":[
        {"name":"Factor","in_out":"input","socket_type":"float","minimum":0,"maximum":1,"default_number":0.5}]},
    {"op":"add_node","node":"Frame","type":"NodeFrame"},
    {"op":"set_frame","node":"Frame","label":"A Frame"},
], create_if_missing=True)
assert group["changed"] and bpy.data.node_groups["H9GraphGroup"].nodes["Frame"].label == "A Frame"
print("PASS: create, exact socket edits, links, ramps, curves, disposable dry run, atomic rejection, remove, group interface and frame")

from unittest.mock import patch as inject
from blender_chatgpt_bridge.graph_codec import graph_revision
from blender_chatgpt_bridge.operations.graph_edit_ops import NodeOperations
from blender_chatgpt_bridge.operations.graph_editing import BlenderGraph

port = BlenderGraph(bpy, material, "material", tree.name)
before = graph_revision(port.snapshot())
old_output = next(node for node in tree.nodes if node.bl_idname == "ShaderNodeOutputMaterial")
real_apply = NodeOperations.apply

def inject_after_switch(self, operation, undo):
    real_apply(self, operation, undo)
    if operation["op"] == "set_node":
        raise RuntimeError("Injected after actual output activation")


with inject.object(NodeOperations, "apply", inject_after_switch):
    try:
        port.patch({"ops": [
            {"op": "add_node", "node": "Alternate", "type": "ShaderNodeOutputMaterial"},
            {"op": "set_node", "node": "Alternate", "props": [{"name": "is_active_output", "boolean": True}]},
        ]}, before)
    except RuntimeError as error:
        assert str(error) == "Injected after actual output activation"
    else:
        raise AssertionError("Expected fault injection")
assert graph_revision(port.snapshot()) == before
assert old_output.is_active_output and tree.nodes.get("Alternate") is None
print("PASS: live journal restores the original active output after an injected RNA failure")

from blender_chatgpt_bridge.command_queue import CommandQueue
from blender_chatgpt_bridge.dispatcher import is_mutating
queue = CommandQueue()
queue_context = BridgeContext(queue=queue)

def submit(args, session_id=queue.session_id):
    return queue.submit(uuid.uuid4().hex, "edit_material_graph", args, is_mutating("edit_material_graph"),
                        operation_id=args["operation_id"], expected_session_id=session_id)

command = {"target_kind": "material", "target_name": name, "expected_revision": before,
           "operation_id": "wp4-replay", "expected_session_id": queue.session_id,
           "ops": [{"op": "add_node", "node": "Once", "type": "ShaderNodeValue"}]}
first = submit(command)
assert submit(command) is first
queue.execute_pending(lambda operation, args: dispatch(operation, args, queue_context))
assert first.response["ok"] and submit(command) is first and len([n for n in tree.nodes if n.name == "Once"]) == 1
for args, expected_session in (
    ({**command, "ops": [{"op": "remove_node", "node": "Once"}]}, queue.session_id),
    ({**command, "operation_id": "wp4-wrong-session"}, str(uuid.uuid4())),
):
    try:
        submit(args, expected_session)
    except BridgeError as error:
        assert error.code == "OPERATION_CONFLICT"
    else:
        raise AssertionError("Wrong session or replay fingerprint was accepted")
stale = submit({**command, "operation_id": "wp4-stale",
                "ops": [{"op": "add_node", "node": "Stale", "type": "ShaderNodeValue"}]})
queue.execute_pending(lambda operation, args: dispatch(operation, args, queue_context))
assert stale.response["error"]["code"] == "REVISION_CONFLICT" and tree.nodes.get("Stale") is None
print("PASS: real command queue binds session and operation fingerprint, replays once and rejects stale revisions")
