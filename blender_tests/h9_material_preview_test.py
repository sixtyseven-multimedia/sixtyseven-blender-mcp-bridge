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


def assert_calibration_uvs():
    import numpy as np
    from blender_chatgpt_bridge.preview_geometry import geometry

    before = snapshot()
    invalid = []
    for kind in ("plane", "curved_panel", "torus", "sphere", "cylinder", "chamfered_box"):
        mesh = bpy.data.meshes.new("Calibration UV test")
        try:
            geometry(mesh, kind)
            layer = mesh.uv_layers.active
            if layer is None or not mesh.polygons:
                invalid.append((kind, "missing UV layer or faces"))
                continue
            for face in mesh.polygons:
                points = [layer.uv[i].vector.copy() for i in face.loop_indices]
                area = abs(sum(p.cross(q) for p, q in zip(points, points[1:] + points[:1]))) / 2
                if not area > 1e-10:
                    invalid.append((kind, face.index, area))
                    break
        finally:
            bpy.data.meshes.remove(mesh)

    # A black emission surface removes lighting variation. The central crop
    # excludes the silhouette and bevel, so only the UV checker gives contrast.
    material = bpy.data.materials.new("UV contrast probe")
    try:
        tree = material.node_tree
        output = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
        black = tree.nodes.new("ShaderNodeEmission")
        black.inputs["Strength"].default_value = 0
        tree.links.new(black.outputs[0], output.inputs["Surface"])
        with tempfile.TemporaryDirectory() as work:
            result = dispatch("render_preview", {"view_mode": "material", "material_names": [material.name],
                              "geometry": "chamfered_box", "uv_test": True, "lighting": "studio_neutral",
                              "width": 256, "height": 256, "samples": 8, "format": "png"}, BridgeContext(temp_dir=work))
            path = Path(work) / "checker.png"
            path.write_bytes(base64.b64decode(result["image_base64"]))
            image = bpy.data.images.load(str(path), check_existing=False)
            try:
                crop = np.asarray(image.pixels[:]).reshape(256, 256, 4)[76:180, 76:180, :3]
                low, high = np.percentile(crop.mean(axis=2), [10, 90])
                contrast = float(high - low)
            finally:
                bpy.data.images.remove(image)
    finally:
        bpy.data.materials.remove(material)
    assert snapshot() == before
    print("Calibration UV failures", invalid, "checker P90-P10", contrast)
    assert contrast > 0.1, contrast
    assert not invalid, invalid


assert_calibration_uvs()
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
