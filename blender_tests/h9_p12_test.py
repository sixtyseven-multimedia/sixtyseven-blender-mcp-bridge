"""Exercise managed image and UV references plus the P-12 analysis counterexample."""
from pathlib import Path
import sys
from uuid import uuid4

import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.graph_codec import graph_revision
from blender_chatgpt_bridge.operations.graph_editing import BlenderGraph
from blender_chatgpt_bridge.protocol import BridgeError

session = str(uuid4())
context = BridgeContext()
obj = bpy.context.scene.objects["Cube"]
material = bpy.data.materials.new("P12 Material")
obj.data.materials.clear()
obj.data.materials.append(material)

def call(operation, **args):
    return dispatch(operation,args,context)

def revision():
    graph = BlenderGraph(bpy, material, "material", material.node_tree.name)
    return graph_revision(graph.snapshot())

def patch(ops, dry=False):
    return call("edit_material_graph", target_kind="material", target_name=material.name,
                expected_revision=revision(), operation_id=uuid4().hex,
                expected_session_id=session, ops=ops, validate_only=dry)

def reject(ops):
    before = revision()
    for dry in (True, False):
        try:
            patch(ops,dry)
        except BridgeError as error:
            assert error.code == "VALIDATION_ERROR", (error.code,error.details)
        else:
            raise AssertionError("Unexpected authoring reference")
    assert revision() == before

call("manage_images", action="create_generated", image_name="P12 Grid", width=32, height=32, kind="checker")
bpy.data.images.new("P12 Unmanaged",width=4,height=4)
reject([{"op":"add_node","node":"Unmanaged","type":"ShaderNodeTexImage",
         "values":[{"socket":"Image","image_name":"P12 Unmanaged"}]}])
reject([{"op":"add_node","node":"Bad UV","type":"ShaderNodeUVMap",
         "props":[{"name":"uv_map","text":"Does Not Exist"}]}])
uv = obj.data.uv_layers.active.name
ops = [
    {"op":"add_node","node":"UV Binding","type":"ShaderNodeUVMap","props":[{"name":"uv_map","text":uv}]},
    {"op":"add_node","node":"Test Texture","type":"ShaderNodeTexImage","values":[{"socket":"Image","image_name":"P12 Grid"}]},
    {"op":"add_node","node":"Normal Conversion","type":"ShaderNodeNormalMap"},
    {"op":"link","from_node":"UV Binding","from_socket":"UV","to_node":"Test Texture","to_socket":"Vector"},
    {"op":"link","from_node":"Test Texture","from_socket":"Color","to_node":"Normal Conversion","to_socket":"Color"},
    {"op":"link","from_node":"Normal Conversion","from_socket":"Normal","to_node":"Principled BSDF","to_socket":"Normal"},
]
before = revision()
preview = patch(ops,True)
assert revision() == before
live = patch(ops,False)
assert preview["revision_after"] == live["revision_after"]

def findings():
    result = call("analyze_material",target_name=material.name,finding_limit=64)
    assert not any(item["severity"]=="error" for item in result["findings"])
    return {item["rule_id"] for item in result["findings"]}

call("manage_images",action="set_colorspace",image_name="P12 Grid",colorspace="srgb")
assert "TEXTURE_DATA_SPACE" in findings()
call("manage_images",action="set_colorspace",image_name="P12 Grid",colorspace="non_color")
assert "TEXTURE_DATA_SPACE" not in findings()
print("PASS: P-12 managed image, invalid UV and unmanaged image rejection, parity and color-space counterexample")


import hashlib
import json
import base64
import tempfile

directory = Path(__file__).resolve().parents[1]/"docs"/"evidence"/"h9"/"P-01-P-12"
directory.mkdir(exist_ok=True)
images = []
with tempfile.TemporaryDirectory() as work:
    context.temp_dir = work
    for lighting in ("studio_neutral","backlit_glass","dark_room_emissive"):
        out = call("render_preview",view_mode="material",material_names=[material.name],geometry="sphere",
                   lighting=lighting,width=192,height=144,format="png",samples=4)
        payload = base64.b64decode(out["image_base64"])
        file = directory/f"P12-{lighting}.png"
        file.write_bytes(payload)
        images.append({"file":file.name,"sha256":hashlib.sha256(payload).hexdigest(),
                       "statistics":out["statistics"]})
(directory/"P12-normal-map-report.json").write_text(json.dumps(images,indent=2)+"\n",encoding="utf-8")
print("PASS: P-12 three controlled preview lighting conditions")
