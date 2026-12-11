"""Exercise reference definitions and round-trip supported material state."""
import json
import sys
import uuid
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch

session = str(uuid.uuid4())

def library(action, **args):
    if action in {"instantiate", "save"}:
        args.update(operation_id=uuid.uuid4().hex, expected_session_id=session)
    return dispatch("material_library", {"action": action, **args}, BridgeContext())

listing = library("list")
assert len(listing["definitions"]) == 15
for item in listing["definitions"]:
    key = item["name"]
    assert library("validate", definition_name=key)["valid"], key
    result = library("instantiate", definition_name=key, material_name=key)
    reused = library("instantiate", definition_name=key, material_name=key, if_exists="reuse")
    assert result["graph_revision"] == reused["graph_revision"] and reused["reused"]
key = "metal_polished"
reference = library("instantiate", definition_name=key, material_name=key, if_exists="reuse")
exported = library("export", material_name=key)
assert not exported["unsupported"], exported["unsupported"]
bpy.data.materials.remove(bpy.data.materials[key])
result = library("instantiate", definition=json.dumps(exported["definition"]), material_name=key)
assert result["graph_revision"] == reference["graph_revision"], (result, reference)
analysis = dispatch("analyze_material", {"target_kind": "material", "target_name": key}, BridgeContext())
assert "USAGE_UNUSED" in {item["rule_id"] for item in analysis["findings"]}
assert analysis["graph_revision"] == result["graph_revision"]
print("PASS: 15 archetypes, digest reuse, g2 export round trip and material analysis")
