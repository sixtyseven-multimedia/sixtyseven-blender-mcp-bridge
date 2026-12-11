"""Exercise revision-bound material slots in a disposable scene."""
import sys
import uuid
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

session = str(uuid.uuid4())
obj = bpy.context.scene.objects["Cube"]
context = BridgeContext()

def slots(action, name=obj.name, **kwargs):
    args = {"action": action, "object_name": name, **kwargs}
    if action != "list":
        args.update(expected_session_id=session, operation_id=uuid.uuid4().hex)
    return dispatch("manage_material_slots", args, context)

def rejection(code, action, **kwargs):
    try:
        slots(action, **kwargs)
    except BridgeError as error:
        assert error.code == code, (error.code, error.details)
    else:
        raise AssertionError(f"{action} accepted unexpectedly")

obj.data.materials.clear()
red = bpy.data.materials.new("WP7 Red")
blue = bpy.data.materials.new("WP7 Blue")
base = slots("list")
first = slots("add_slot", expected_slots_revision=base["slots_revision"], material_name=red.name)
second = slots("add_slot", expected_slots_revision=first["slots_revision"])
third = slots("assign", expected_slots_revision=second["slots_revision"], material_name=blue.name, slot_index=1)
assert [item["material_name"] for item in third["slots"]] == [red.name, blue.name]
tag = obj.data.attributes.new("mcp_tag_example", "BOOLEAN", "FACE")
tag.data[1].value = True
before = slots("list")
args = dict(expected_slots_revision=before["slots_revision"], expected_mesh_revision=before["mesh_revision"],
            expected_tag_revision=before["tag_revision"], slot_index=1, face_tag="example")
tag.data[2].value = True
rejection("REVISION_CONFLICT", "assign_faces", **args)
assert all(face.material_index == 0 for face in obj.data.polygons)
tag.data[2].value = False
after = slots("assign_faces", **args)
assert after["slots"][1]["face_count"] == 1
moved = slots("move_slot", expected_slots_revision=after["slots_revision"], expected_mesh_revision=after["mesh_revision"],
              slot_index=1, to_index=0)
assert moved["slots"][0]["material_name"] == blue.name and moved["slots"][0]["face_count"] == 1
other = obj.copy()
bpy.context.scene.collection.objects.link(other)
rejection("VALIDATION_ERROR", "set_link", expected_slots_revision=moved["slots_revision"], slot_index=0, link="OBJECT")
linked = slots("set_link", expected_slots_revision=moved["slots_revision"], slot_index=0, link="OBJECT",
               allow_shared=True)
assert linked["slots"][0]["link"] == "OBJECT" and other.material_slots[0].link == "DATA"
removed = slots("remove_slot", expected_slots_revision=linked["slots_revision"], expected_mesh_revision=linked["mesh_revision"],
                slot_index=0, replacement_index=1, allow_shared=True)
assert removed["slots"][0]["material_name"] == red.name and removed["slots"][0]["face_count"] == 6
print("PASS: empty slots, assignment, tag race, face assignment, reindexing and shared-data guard")


from unittest.mock import patch
from blender_chatgpt_bridge.operations import material_slots as implementation

reference = obj.copy()
reference.name = "WP7 Independent"
reference.data = obj.data.copy()
bpy.context.scene.collection.objects.link(reference)
dst = slots("list",name=reference.name)
src = slots("list")
copied = dispatch("manage_material_slots", {
    "action":"copy_from","source_name":obj.name,"expected_slots_revision":src["slots_revision"],
    "targets":[{"object_name":reference.name,"expected_slots_revision":dst["slots_revision"],
                "expected_mesh_revision":dst["mesh_revision"]}],
    "operation_id":uuid.uuid4().hex,"expected_session_id":session,
},BridgeContext())
assert copied["objects"][0]["slots"][0]["material_name"] == red.name

before = [slots("list"), slots("list",name=reference.name)]
original_describe = implementation.describe
calls = 0

def fail_after_changes(target, users):
    global calls
    calls += 1
    if calls == 3:
        raise BridgeError("OPERATION_ABORTED","Injected after remap writes.",status=409)
    return original_describe(target,users)

arguments = {
    "action":"remap","material_name":red.name,"replacement_material_name":blue.name,"allow_shared":True,
    "targets":[{"object_name":state["object_name"],"expected_slots_revision":state["slots_revision"]} for state in before],
    "operation_id":uuid.uuid4().hex,"expected_session_id":session,
}
with patch.object(implementation,"describe",side_effect=fail_after_changes):
    try:
        dispatch("manage_material_slots",arguments,BridgeContext())
    except BridgeError as error:
        assert error.code == "OPERATION_ABORTED" and error.details["recovery"] == "rolled_back"
    else:
        raise AssertionError("Injected remap unexpectedly succeeded")
assert [slots("list"), slots("list",name=reference.name)] == before
assert obj.data.materials[0] == red and reference.data.materials[0] == red

from blender_chatgpt_bridge import bridge_server
from blender_chatgpt_bridge.protocol import PROTOCOL_VERSION
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json
import time

# Use the bridge-owned replay store, which the direct dispatcher tests bypass.
server = bridge_server.start_bridge(0, "wp7-prematerial-token", None, 10, 10)
port = server.server.server_address[1]
def http(operation,args):
    packet={"protocol_version":PROTOCOL_VERSION,"operation":operation,"args":args,"request_id":str(uuid.uuid4())}
    request=Request(f"http://127.0.0.1:{port}/v1/commands",data=json.dumps(packet).encode(),
                    headers={"Authorization":"Bearer wp7-prematerial-token","Content-Type":"application/json"})
    try:
        with urlopen(request,timeout=8) as response:
            return json.load(response)
    except HTTPError as error:
        return json.load(error)

def invoke(operation,args):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(http,operation,args)
        end=time.monotonic()+10
        while not future.done() and time.monotonic()<end:
            server.execute_pending()
            time.sleep(.005)
        return future.result()

try:
    status=invoke("get_status",{})
    arguments["expected_session_id"]=status["result"]["session_id"]
    first=invoke("manage_material_slots",arguments)
    assert first["ok"] and first["result"]["changed"],first
    replay=invoke("manage_material_slots",arguments)
    assert replay["result"]==first["result"],replay
    conflict=invoke("manage_material_slots",{**arguments,"replacement_material_name":red.name})
    assert conflict["error"]["code"]=="OPERATION_CONFLICT",conflict
finally:
    bridge_server.stop_bridge()
print("PASS: copy, two-target remap rollback, identical HTTP replay and changed-argument conflict")
