"""Validation and addressing of blender_scene_controls without Blender (protocol 1.8.0)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))

from blender_chatgpt_bridge.operations import scene_controls as sc  # noqa: E402
from blender_chatgpt_bridge.protocol import ERROR_CODES, PROTOCOL_VERSION, BridgeError  # noqa: E402
from blender_chatgpt_bridge.validation import OPERATION_NAMES, validate_operation_args  # noqa: E402

SESSION = "a1087f22-0339-4239-8c31-f90e86f34eff"
REF = {"id_type": "SCENE", "id_name": "Scene", "path": '["R67 Licht"]'}


def change(**extra):
    return {**REF, "expected_revision": "0" * 20, **extra}


def write(action, *changes):
    return {"action": action, "changes": list(changes), "operation_id": "op-1", "expected_session_id": SESSION}


class SceneControlsValidation(unittest.TestCase):
    def code(self, args):
        with self.assertRaises(BridgeError) as caught:
            sc.validate("scene_controls", args)
        return caught.exception.code

    def test_registered(self):
        self.assertEqual(PROTOCOL_VERSION, "1.8.0")
        self.assertIn("scene_controls", OPERATION_NAMES)
        for code in ("CONTROL_NOT_FOUND", "CONTROL_REVISION_CONFLICT", "CONTROL_BATCH_REJECTED", "CONTROL_BATCH_FAILED",
                     "CONTROL_NO_DEFAULT", "CONTROL_ANIMATED", "CONTROL_DRIVEN"):
            self.assertIn(code, ERROR_CODES)

    def test_list_defaults(self):
        self.assertEqual(sc.validate("scene_controls", {"action": "list"}),
                         {"action": "list", "kind": None, "offset": 0, "limit": 25})
        self.assertEqual(self.code({"action": "list", "limit": 101}), "VALIDATION_ERROR")
        self.assertEqual(self.code({"action": "list", "changes": []}), "VALIDATION_ERROR")

    def test_writes_need_binding_and_revision(self):
        self.assertEqual(self.code({"action": "set", "changes": [change(value=1)]}), "VALIDATION_ERROR")
        self.assertEqual(self.code(write("set", {**REF, "value": 1})), "VALIDATION_ERROR")
        parsed = validate_operation_args("scene_controls", write("set", change(value=0.5)))
        self.assertEqual(parsed["changes"][0]["value"], 0.5)

    def test_addressing(self):
        self.assertEqual(self.code({"action": "get", "controls": [{"label": "R67 Licht"}]}), "VALIDATION_ERROR")
        cid = sc.control_id("SCENE", "Scene", '["R67 Licht"]')
        self.assertEqual(sc.decode_control_id(cid), ("SCENE", "Scene", '["R67 Licht"]'))
        parsed = sc.validate("scene_controls", {"action": "get", "controls": [{"control_id": cid}]})
        self.assertEqual(parsed["controls"][0], REF)
        self.assertEqual(self.code({"action": "get", "controls": [{"control_id": cid, **REF}]}), "VALIDATION_ERROR")
        self.assertEqual(self.code({"action": "get", "controls": [{"control_id": "ctl1.@@"}]}), "VALIDATION_ERROR")

    def test_paths_are_parsed_never_evaluated(self):
        self.assertEqual(sc.canonical_path("['R67 Licht']"), '["R67 Licht"]')
        self.assertEqual(sc.parse_path('nodes["Aging"].outputs[0].default_value'),
                         ("node", "Aging", "outputs[0].default_value"))
        self.assertEqual(sc.parse_path(sc.prop_path('a"b\\c')), ("prop", 'a"b\\c', None))
        for path in ("frame_current", '["x"].real', '__import__("os")', 'nodes["A"].inputs[0].default_value'):
            with self.assertRaises(BridgeError):
                sc.parse_path(path)

    def test_keyframe_rules(self):
        parsed = sc.validate("scene_controls", write("keyframe", change(value=1, frame=48)))
        self.assertEqual(parsed["changes"][0]["interpolation"], "CONSTANT")
        self.assertEqual(self.code(write("keyframe", change(value=1))), "VALIDATION_ERROR")
        self.assertEqual(self.code(write("keyframe", change(frame=1, remove=True, value=1))), "VALIDATION_ERROR")
        self.assertEqual(self.code(write("keyframe", change(frame=1, interpolation="EASE"))), "VALIDATION_ERROR")
        self.assertEqual(self.code(write("reset", change(value=1))), "VALIDATION_ERROR")

    def test_validation_is_idempotent(self):
        cid = sc.control_id("SCENE", "Scene", '["R67 Licht"]')
        for args in ({"action": "list"}, {"action": "get", "controls": [{"control_id": cid}]},
                     write("set", change(value=1)), write("reset", change()),
                     write("keyframe", change(frame=4, value=1)), write("keyframe", change(frame=4, remove=True))):
            once = sc.validate("scene_controls", args)
            self.assertEqual(sc.validate("scene_controls", dict(once)), once)
            self.assertEqual(validate_operation_args("scene_controls", validate_operation_args("scene_controls", args)),
                             validate_operation_args("scene_controls", args))

    def test_batch_limits(self):
        self.assertEqual(self.code(write("set", *[change(value=1)] * 33)), "VALIDATION_ERROR")
        self.assertEqual(self.code({"action": "get", "controls": []}), "VALIDATION_ERROR")
        self.assertEqual(self.code(write("set", change(value=float("nan")))), "VALIDATION_ERROR")
        self.assertEqual(self.code(write("set", change(vector=[1]))), "VALIDATION_ERROR")


if __name__ == "__main__":
    unittest.main()
