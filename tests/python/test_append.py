"""Validation of blender_inspect_blend and blender_append without Blender (protocol 1.9.0)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))
from blender_chatgpt_bridge.operations.append import BUDGET, _budget, validate  # noqa: E402
from blender_chatgpt_bridge.protocol import BridgeError, PROTOCOL_VERSION  # noqa: E402

SESSION = "a1087f22-0339-4239-8c31-f90e86f34eff"


def plan(**resources):
    base = {"objects": 1, "datablocks": 3, "base": {"vertices": 8}, "evaluated": {"faces": 6}, "estimated_bytes": 1000}
    base.update(resources)
    return {"resources": base}


class AppendValidation(unittest.TestCase):
    def test_protocol(self):
        self.assertEqual(PROTOCOL_VERSION, "1.9.0")

    def test_inspect_defaults_and_detail(self):
        self.assertEqual(validate("inspect_blend", {"relative_path": "a.blend"}),
                         {"relative_path": "a.blend", "kind": "objects", "offset": 0, "limit": 50})
        detail = validate("inspect_blend", {"relative_path": "a.blend", "detail": {"kind": "scene", "name": "Scene"}})
        self.assertEqual(detail["detail"], {"kind": "scene", "name": "Scene"})
        for bad in ({"relative_path": "a.blend", "kind": "meshes"}, {"relative_path": "a.blend", "limit": 0},
                    {"relative_path": "a.blend", "limit": 5, "detail": {"kind": "object", "name": "A"}},
                    {"relative_path": "a.blend", "detail": {"kind": "object"}}, {"relative_path": "a.blend", "extra": 1}):
            with self.assertRaises(BridgeError):
                validate("inspect_blend", bad)

    def test_append_binding_and_items(self):
        args = {"relative_path": "a.blend", "items": [{"kind": "object", "name": "A"}],
                "operation_id": "op-1", "expected_session_id": SESSION}
        clean = validate("append", args)
        self.assertEqual((clean["dry_run"], clean["reuse_materials"], clean["exclude_types"], clean["target_collection"]),
                         (False, False, [], None))
        self.assertNotIn("operation_id", validate("append", {"relative_path": "a.blend", "dry_run": True,
                                                             "items": [{"kind": "object", "name": "A"}]}))
        for change in ({"operation_id": None, "expected_session_id": None}, {"items": []},
                       {"items": [{"kind": "object", "name": "A"}] * 2}, {"items": [{"kind": "scene", "name": "S"}]},
                       {"exclude_types": ["TEXT"]}, {"exclude_types": ["CAMERA", "CAMERA"]}, {"offset": [1, 2]},
                       {"offset": [1, 2, float("nan")]}, {"target_collection": "x" * 64}, {"reuse_materials": 1}):
            bad = {**args, **change}
            bad = {k: v for k, v in bad.items() if v is not None}
            with self.assertRaises(BridgeError, msg=change):
                validate("append", bad)

    def test_budget(self):
        self.assertEqual(_budget(plan(), BUDGET)["exceeded"], [])
        exceeded = _budget(plan(base={"vertices": BUDGET["base_vertices"] + 1}), BUDGET)["exceeded"]
        self.assertEqual([e["metric"] for e in exceeded], ["base_vertices"])
        tight = _budget(plan(), {**BUDGET, "evaluated_faces": 5})["exceeded"]
        self.assertEqual(tight, [{"metric": "evaluated_faces", "value": 6, "limit": 5}])


if __name__ == "__main__":
    unittest.main()
