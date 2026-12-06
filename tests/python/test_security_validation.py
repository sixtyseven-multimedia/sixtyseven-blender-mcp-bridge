from __future__ import annotations

import math
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.security import extract_bearer_token, generate_token, token_matches
from blender_chatgpt_bridge.validation import validate_operation_args, validate_request_envelope


class SecurityValidationTests(unittest.TestCase):
    def test_token_generation_and_compare(self) -> None:
        token = generate_token()
        self.assertGreaterEqual(len(token), 43)
        self.assertTrue(token_matches(token, token))
        self.assertFalse(token_matches(token, token + "x"))
        self.assertEqual(extract_bearer_token(f"Bearer {token}"), token)

    def test_request_envelope_rejects_unknown_operation(self) -> None:
        with self.assertRaises(BridgeError) as ctx:
            validate_request_envelope({"request_id": str(uuid.uuid4()), "operation": "execute_python", "args": {}})
        self.assertEqual(ctx.exception.code, "UNSUPPORTED_OPERATION")

    def test_rejects_nan_and_validates_exact_delete_names(self) -> None:
        with self.assertRaises(BridgeError):
            validate_request_envelope({"request_id": str(uuid.uuid4()), "operation": "set_transform", "args": {"name": "Cube", "location": [math.nan, 0, 0]}})
        self.assertEqual(validate_operation_args("delete_objects", {"names": ["Cube*"]}), {"names": ["Cube*"]})
        with self.assertRaises(BridgeError) as ctx:
            validate_operation_args("delete_objects", {"names": [{}]})
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")

    def test_render_and_save_validation(self) -> None:
        with self.assertRaises(BridgeError):
            validate_operation_args("render_preview", {"width": 1024, "height": 1025})
        with self.assertRaises(BridgeError):
            validate_operation_args("save_copy", {"relative_path": "../scene.blend"})
        self.assertEqual(validate_operation_args("save_copy", {"relative_path": "scene.blend"})["relative_path"], "scene.blend")

    def test_save_copy_rejects_rooted_and_drive_prefixed_paths(self) -> None:
        for path in (r"\\server\share\copy.blend", r"\\?\UNC\server\share\copy.blend", r"\copy.blend", "/copy.blend",
                     r"C:\copy.blend", "C:/copy.blend", "C:copy.blend", r"C:folder\copy.blend", "c:copy.blend"):
            with self.subTest(path=path):
                with self.assertRaises(BridgeError) as ctx:
                    validate_operation_args("save_copy", {"relative_path": path})
                self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        for path in ("copy.blend", r"folder\copy.blend", "folder/copy.blend"):
            with self.subTest(path=path):
                self.assertEqual(validate_operation_args("save_copy", {"relative_path": path})["relative_path"], path)


if __name__ == "__main__":
    unittest.main()
