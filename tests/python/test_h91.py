import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"blender_addon"))
from blender_chatgpt_bridge.texture_sets import classify, scan
from blender_chatgpt_bridge.validation import validate_operation_args
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.texture_headers import MAX_HEADER_BYTES


class TextureTests(unittest.TestCase):
    def test_roles(self):
        for role, tags in {"color":"diff albedo col color basecolor", "normal":"nor_gl normal_gl",
                           "directx":"nor_dx", "normal_unknown":"nor", "height":"disp height",
                           "roughness":"rough roughness", "metallic":"metal metallic"}.items():
            for tag in tags.split():
                self.assertEqual(classify(f"textures/test_{tag}_4K.png"), (role,"textures/test"))

    def test_scan_budget(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)/"textures"
            folder.mkdir()
            (folder/"long.png").write_bytes(b"x"*(MAX_HEADER_BYTES+100))
            context=SimpleNamespace(project_root=root)
            with patch("blender_chatgpt_bridge.texture_sets.inspect_header",return_value=SimpleNamespace(width=1,height=1)) as header:
                result=scan(context,{})
                self.assertEqual(len(header.call_args.args[1]), MAX_HEADER_BYTES)
                self.assertEqual(result["files"][0]["bytes"],MAX_HEADER_BYTES+100)
            for i in range(257):
                (folder/f"file{i}.txt").touch()
            result=scan(context,{})
            self.assertTrue(result["scan_incomplete"])
            self.assertEqual(len(result["skipped"]),256)

    def test_links(self):
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)/"textures"
            folder.mkdir()
            try:
                (folder/"external").symlink_to(root,target_is_directory=True)
            except OSError:
                self.skipTest("Symlink creation unavailable")
            result=scan(SimpleNamespace(project_root=root),{})
            self.assertEqual(result["skipped"][0]["reason"],"PATH_OUTSIDE_PROJECT_ROOT")

    def test_contract(self):
        for operation, args in [
            ("manage_images",dict(action="scan",limit=65)),
            ("material_library",dict(action="from_texture_set",set_key="oak",name="Oak",mapping="box",
                                     real_size_m=[1,1],validate_only=False)),
            ("render_preview",dict(view_mode="solid",view="custom")),
            ("render_preview",dict(view_mode="scene",cavity=True)),
            ("render_preview",dict(view_mode="matcap",views=["iso"])),
            ("render_preview",dict(view_mode="solid",frame_names=["Cube"],focus_names=["Cube"]))]:
            with self.assertRaises(BridgeError):
                validate_operation_args(operation,args)
