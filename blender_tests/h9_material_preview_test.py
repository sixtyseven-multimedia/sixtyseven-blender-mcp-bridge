"""Run three material-lighting pairs and verify isolated scene ownership."""
import base64
import sys
import tempfile
import uuid
from pathlib import Path
import bpy

assert bpy.app.background and not bpy.data.filepath
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch

def snapshot():
    return (bpy.context.scene.name, bpy.context.mode, bpy.context.scene.render.engine,
            tuple(sorted(item.name for item in bpy.context.selected_objects)),
            tuple((key, tuple(sorted(item.name for item in getattr(bpy.data, key))))
                  for key in ("objects", "meshes", "materials", "worlds", "lights", "cameras", "scenes", "images")))

def assert_localized_background():
    from blender_chatgpt_bridge.operations.material_preview import environment

    before = snapshot()
    world = bpy.data.worlds.new("Localized Preview")
    try:
        background = next(node for node in world.node_tree.nodes
                          if node.bl_idname == "ShaderNodeBackground")
        background.name = "Hintergrund"
        environment(bpy, world, {"lighting": "studio_neutral"})
        assert background.inputs["Color"].links[0].from_node.name == "Preview Gradient"
    finally:
        bpy.data.worlds.remove(world)
    assert snapshot() == before


assert_localized_background()
session = str(uuid.uuid4())
roles = [("metal_brushed", "chamfered_box", "studio_neutral"),
         ("glass_clear", "sphere", "backlit_glass"),
         ("emissive_panel", "curved_panel", "dark_room_emissive")]
with tempfile.TemporaryDirectory() as work:
    context = BridgeContext(temp_dir=work)
    for material, _, _ in roles:
        dispatch("material_library", {"action": "instantiate", "definition_name": material,
                 "material_name": material, "expected_session_id": session, "operation_id": uuid.uuid4().hex}, context)
    for material, geometry, lighting in roles:
        before = snapshot()
        result = dispatch("render_preview", {"view_mode": "material", "material_names": [material],
            "geometry": geometry, "lighting": lighting, "width": 256, "height": 256,
            "samples": 8, "format": "png"}, context)
        assert snapshot() == before, (snapshot(), before)
        data = base64.b64decode(result["image_base64"])
        assert data.startswith(b"\x89PNG") and result["statistics"]["materials"][0]["material_name"] == material
        (root / "docs" / "evidence" / "h9" / f"wp11-{material}.png").write_bytes(data)
        print(material, result["statistics"])
    result = dispatch("render_preview", {"view_mode": "material", "material_names": ["metal_brushed", "emissive_panel"],
                      "layout": "sheet", "width": 128, "height": 64, "samples": 2, "format": "jpeg",
                      "max_bytes": 262144, "uv_test": True}, context)
    assert "statistics" not in result and result["byte_size"] <= 262144 and snapshot() == before
print("PASS: PNG roles, native cell statistics, JPEG sheet budget and unchanged source datablocks")


def assert_primary_error_survives_cleanup():
    from unittest.mock import patch
    from blender_chatgpt_bridge.operations import material_preview as preview
    from blender_chatgpt_bridge.protocol import BridgeError

    original_cleanup = preview.cleanup_scene

    def cleanup_then_fail(*args):
        original_cleanup(*args)
        raise BridgeError("RENDER_FAILED", "Injected cleanup fault.", details={"cleanup_failures": 1})

    before = snapshot()
    primary = BridgeError("BUDGET_EXCEEDED", "Injected render fault.", details={"original": True})
    with patch.object(preview, "cleanup_scene", cleanup_then_fail):
        try:
            with preview.material_scene(bpy, {"material_names": ["metal_brushed"], "width": 64,
                                               "height": 64, "samples": 1}):
                raise primary
        except BridgeError as error:
            assert error is primary
            assert error.details == {"original": True, "cleanup_failures": 1}
        else:
            raise AssertionError("Primary render failure was swallowed")
    assert snapshot() == before


assert_primary_error_survives_cleanup()
print("PASS: original render failure remains primary if cleanup also fails")
