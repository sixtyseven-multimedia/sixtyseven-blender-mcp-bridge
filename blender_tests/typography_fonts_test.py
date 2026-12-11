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
