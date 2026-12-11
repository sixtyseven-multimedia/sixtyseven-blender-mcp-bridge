"""Verify tag revision, rollback, and replay using a throwaway Blender session."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from unittest.mock import patch

import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "blender_addon"))
from blender_chatgpt_bridge import bridge_server
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import selection_tools
from blender_chatgpt_bridge.protocol import BridgeError, PROTOCOL_VERSION
from blender_chatgpt_bridge.revision import mesh_revision, tag_revision

assert bpy.app.background and not bpy.data.filepath
obj = bpy.data.objects["Cube"]
data = obj.data
revision = mesh_revision(data)
selection = {"domain": "faces", "criteria": [{"by": "indices", "indices": [1, 3]}]}
base = dispatch("select_elements", {"name": obj.name, "selection": selection}, BridgeContext())
args = {
    "name": obj.name, "selection": selection, "tag": "panel", "tag_action": "set",
    "expected_mesh_revision": revision, "expected_tag_revision": base["tag_revision"],
    "expected_selection_digest": base["digest"], "operation_id": "test-tags",
    "expected_session_id": str(uuid4())
}
initial_tag_rev = tag_revision(data)
failure = BridgeError("OPERATION_ABORTED", "Test failure after tag publication.", status=409)
with patch.object(selection_tools, "tag_revision", side_effect=[initial_tag_rev, failure]):
    try:
        dispatch("tag_elements", args, BridgeContext())
    except BridgeError as error:
        assert error is failure and error.details["recovery"] == "rolled_back"
    else:
        raise AssertionError("Expected the injected tag error.")
assert data.attributes.get("mcp_tag_panel") is None
assert mesh_revision(data) == revision and tag_revision(data) == initial_tag_rev

scratch = root / ".tmp" / "h8-tag-loopback"
scratch.mkdir(parents=True, exist_ok=True)
token = uuid4().hex + uuid4().hex
controller = bridge_server.start_bridge(0, token, str(scratch), 10, 10, f"{uuid4().hex}.jsonl")
port = controller.server.server_address[1]
url = f"http://127.0.0.1:{port}/v1/commands"


def send(operation, params):
    payload = {"protocol_version": PROTOCOL_VERSION, "request_id": str(uuid4()), "operation": operation, "args": params}
    request = Request(url, data=json.dumps(payload).encode(),
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=5) as response:
            return json.load(response)
    except HTTPError as error:
        return json.load(error)


def call(operation, params):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(send, operation, params)
        deadline = time.monotonic() + 6
        while not future.done():
            assert time.monotonic() < deadline
            controller.execute_pending()
            time.sleep(0.005)
        return future.result()


try:
    wrong_session = call("tag_elements", args)
    assert wrong_session["error"]["details"]["reason"] == "session_mismatch"
    assert data.attributes.get("mcp_tag_panel") is None
    args["expected_session_id"] = call("get_status", {})["result"]["session_id"]
    first = call("tag_elements", args)
    assert first["ok"] and first["result"]["count"] == 2, first
    assert call("tag_elements", args)["result"] == first["result"]
    conflict = call("tag_elements", {**args, "tag": "different"})
    assert conflict["error"]["code"] == "OPERATION_CONFLICT"
    assert data.attributes.get("mcp_tag_different") is None
    tag_lookup = {"domain": "faces", "criteria": [{"by": "tag", "name": "panel"}]}
    observed = call("select_elements", {"name": obj.name, "selection": tag_lookup})["result"]
    assert observed["indices"] == [1, 3] and observed["mesh_revision"] == revision
    assert observed["tag_revision"] != initial_tag_rev
    assert call("get_operation_status", {"operation_id": args["operation_id"]})["result"]["state"] == "succeeded"
    for action, indexes, count in (("add", [2], 3), ("remove", [1], 2)):
        selection = {"domain": "faces", "criteria": [{"by": "indices", "indices": indexes}]}
        params = {**args, "tag_action": action, "selection": selection, "operation_id": action,
                  "expected_tag_revision": tag_revision(data)}
        params.pop("expected_selection_digest")
        response = call("tag_elements", params)
        assert response["ok"] and response["result"]["count"] == count, response
        assert mesh_revision(data) == revision
    families = {
        "mesh_deform": {"type": "translate", "delta": [1, 0, 0],
                        "selection": {"domain": "vertices", "criteria": [{"by": "everything"}]}},
        "mesh_construct": {"type": "duplicate", "delta": [0, 0, 3],
                           "selection": {"domain": "faces", "criteria": [{"by": "everything"}]}},
        "mesh_cleanup": {"type": "delete", "selection": {"domain": "faces",
                            "criteria": [{"by": "indices", "indices": [0], "mesh_revision": revision}]}},
    }
    for operation, action in families.items():
        name = "Variant " + operation
        parameters = {"name": obj.name, "new_name": name, "operation_id": operation,
                      "expected_session_id": args["expected_session_id"], "expected_mesh_revision": revision,
                      "steps": [{"step_id": "first", **action}]}
        if operation == "mesh_cleanup":
            parameters["allow_data_loss"] = True
        count = len(bpy.data.objects)
        first = call(operation, parameters)
        assert first["ok"] and first["result"]["name"] == name, first
        assert call(operation, parameters)["result"] == first["result"]
        assert len(bpy.data.objects) == count + 1 and mesh_revision(data) == revision
        conflict = call(operation, {**parameters, "new_name": name + " conflict"})
        assert not conflict["ok"] and conflict["error"]["code"] == "OPERATION_CONFLICT", conflict
    bevel_args = {"name": obj.name, "new_name": "Authenticated Bevel", "operation_id": "bevel-once",
                  "expected_session_id": args["expected_session_id"], "expected_mesh_revision": revision,
                  "selection": {"domain":"edges", "criteria":[{"by":"everything"}]}, "width": 0.1}
    count = len(bpy.data.objects)
    first = call("mesh_bevel", bevel_args)
    assert first["ok"] and first["result"]["name"] == "Authenticated Bevel", first
    assert call("mesh_bevel", bevel_args)["result"] == first["result"]
    assert len(bpy.data.objects) == count + 1 and mesh_revision(data) == revision
    print("PASS: authenticated mesh-family replay, no duplicate variants and conflicting-operation rejection")
    print("PASS: rollback, tag and geometry revisions, authenticated dispatch and operation replay")
finally:
    bridge_server.stop_bridge()
