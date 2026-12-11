"""Run with one or more local fixture paths in BRIDGE_TEST_FONTS, separated by os.pathsep."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

fixtures = [Path(path) for path in os.environ.get("BRIDGE_TEST_FONTS", "").split(os.pathsep) if path]
assert fixtures, "Provide approved local TTF/OTF fixtures in BRIDGE_TEST_FONTS."
for index, fixture in enumerate(fixtures):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with TemporaryDirectory() as root:
        base = Path(root)
        directory = base / "fonts"
        directory.mkdir()
        relative = f"fonts/lettering{fixture.suffix.lower()}"
        shadow = base / relative
        shutil.copyfile(fixture, shadow)
        digest = hashlib.sha256(shadow.read_bytes()).hexdigest()
        context = BridgeContext(project_root=root)
        args = {"text": "Rock’n’Rolla 67", "font": relative, "size": .1, "extrude": .005}
        prior = sum(bool(font.get("_bridge_font_sha256")) for font in bpy.data.fonts)
        mesh = dispatch("create_text", dict(args, name="Mesh"), context)
        assert mesh["font"]["sha256"] == digest
        assert sum(bool(font.get("_bridge_font_sha256")) for font in bpy.data.fonts) == prior
        first = dispatch("create_text", dict(args, name="Editable", result="curve"), context)
        dispatch("create_text", dict(args, name="Duplicate", result="curve"), context)
        assert sum(bool(font.get("_bridge_font_sha256")) for font in bpy.data.fonts) == prior + 1
        assert bpy.data.objects["Editable"].data.font == bpy.data.objects["Duplicate"].data.font
        packed = bpy.data.objects["Editable"].data.font
        assert packed.filepath.startswith("//fonts/embedded-")
        assert hashlib.sha256(packed.packed_file.data).hexdigest() == digest
        from blender_chatgpt_bridge.operations import typography
        original = typography._mesh_data
        attempts = []
        def reject_then_convert(blender, obj, tolerance):
            attempts.append(tolerance)
            if len(attempts) == 1:
                raise BridgeError("GEOMETRY_REJECTED", "Injected weld rejection", status=409)
            return original(blender, obj, tolerance)
        typography._mesh_data = reject_then_convert
        try:
            dispatch("create_text", dict(args, name="Retry bevel", bevel_depth=.0005), context)
            assert attempts == [typography.WELD_METERS, 1e-6]
        finally:
            typography._mesh_data = original

        def reject_all(*_):
            raise BridgeError("GEOMETRY_REJECTED", "Injected bevel rejection", status=409)
        typography._mesh_data = reject_all
        try:
            before = len(bpy.data.meshes), len(bpy.data.fonts)
            try:
                dispatch("create_text", dict(args, name="Invalid bevel", bevel_depth=.001), context)
            except BridgeError as error:
                assert error.details["reason"] == "lettering_bevel_topology"
                assert "Reduce bevel depth" in error.message
            else:
                raise AssertionError("Invalid bevel published")
            assert "Invalid bevel" not in bpy.data.objects
            assert before == (len(bpy.data.meshes), len(bpy.data.fonts))
        finally:
            typography._mesh_data = original

        missing = dict(args, name="Missing", text="🫨")
        try:
            dispatch("create_text", missing, context)
        except BridgeError as error:
            assert error.code == "GLYPH_MISSING"
        else:
            raise AssertionError("Missing glyph was accepted.")
        assert "Missing" not in bpy.data.objects
        filename = base / "proof.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(filename))
        shadow.unlink()
        bpy.ops.wm.open_mainfile(filepath=str(filename))
        packed = bpy.data.objects["Editable"].data.font
        assert hashlib.sha256(packed.packed_file.data).hexdigest() == digest
        dispatch("convert_to_mesh", {"name": "Editable", "new_name": "After reopen",
                                     "expected_revision": first["revision"]}, context)
        print(f"FONT_RUNTIME_OK {fixture.suffix.lower()} digest={digest} outline={first['font']['outline']}")
