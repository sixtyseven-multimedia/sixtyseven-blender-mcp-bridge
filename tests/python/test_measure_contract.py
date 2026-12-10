import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'blender_addon'))

from blender_chatgpt_bridge.dispatcher import is_mutating
from blender_chatgpt_bridge.geometry_pairs import PAIR_WORK_LIMIT, PairBudget
from blender_chatgpt_bridge.operations.measure import (
    BVH_FACE_LIMIT, BVH_TRIANGLE_LIMIT, MESH_LIMITS, PAIR_FACE_LIMIT, PAIR_SECONDS,
)
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.validation import validate_operation_args


class MeasureContractTests(unittest.TestCase):
    def test_documented_runtime_budgets_match_addon_configuration(self):
        root = Path(__file__).resolve().parents[2]
        configuration = json.loads((root / "contract" / "limits.json").read_text(encoding="utf-8"))
        limits = configuration["measureRuntimeBudgets"]
        self.assertEqual(limits["bvh_faces_per_object"], BVH_FACE_LIMIT)
        self.assertEqual(limits["bvh_triangles_per_object"], BVH_TRIANGLE_LIMIT)
        self.assertEqual(limits["pair_faces_combined"], PAIR_FACE_LIMIT)
        self.assertEqual(limits["pair_triangles_combined"], 2 * PAIR_FACE_LIMIT)
        self.assertEqual(limits["pair_vertices_or_edges_combined"], 4 * PAIR_FACE_LIMIT)
        self.assertEqual(limits["pair_seconds_per_request"], PAIR_SECONDS)
        self.assertEqual(limits["pair_work_units_per_request"], PAIR_WORK_LIMIT)
        self.assertEqual(tuple(limits[f"request_{kind}"] for kind in ("vertices", "edges", "faces", "corners")),
                         MESH_LIMITS)

    def test_pair_work_charge_honors_monotonic_deadline(self):
        budget = PairBudget(remaining=10, deadline=3.0)
        with patch("blender_chatgpt_bridge.geometry_pairs.monotonic", side_effect=[2.5, 3.0]):
            budget.consume(2)
            with self.assertRaises(BridgeError) as raised:
                budget.consume(2)
        self.assertEqual(raised.exception.code, "BUDGET_EXCEEDED")
        self.assertIn("time budget", str(raised.exception))
        self.assertEqual(budget.remaining, 8)

    def test_batch_is_read_only_and_normalizes_wire_defaults(self):
        queries = [
            {"id": "b", "type": "bounds", "targets": ["A"]},
            {"id": "d", "type": "distance", "a": {"point": [0, 0, 0]}, "b": {"object": "A"}},
            {"id": "r", "type": "raycast", "targets": ["A"], "origin": [0, 0, 0], "direction": [0, 0, 1]},
            {"id": "c", "type": "closest_point", "target": "A", "point": [0, 0, 0]},
            {"id": "i", "type": "intersects", "a": "A", "b": "B"},
            {"id": "s", "type": "element_stats", "target": "A"},
        ]
        self.assertFalse(is_mutating("measure"))
        result = validate_operation_args("measure", {"queries": queries})["queries"]
        self.assertTrue(all(query["geometry"] == "evaluated" for query in result))
        self.assertEqual(result[0]["frame"], "world")
        self.assertEqual(result[1]["tolerance"], 1e-5)
        self.assertEqual((result[2]["mode"], result[2]["max_hits"]), ("first", 16))
        self.assertEqual(result[4]["tolerance"], 1e-5)

    def test_malformed_batches_raise_validation_error(self):
        bounds = {"id": "b", "type": "bounds", "targets": ["A"]}
        for queries in [
            [],
            [bounds, bounds],
            [{**bounds, "id": "q\n"}],
            [{**bounds, "type": []}],
            [{**bounds, "frame": []}],
            [{**bounds, "geometry": None}],
            [{**bounds, "targets": ["A", "A"]}],
            [{**bounds, "unknown": 1}],
            [{"id": "c", "type": "closest_point", "target": "A", "point": [0, 0, 0], "max_distance": 0}],
        ]:
            with self.subTest(queries=queries), self.assertRaises(BridgeError) as raised:
                validate_operation_args("measure", {"queries": queries})
            self.assertEqual(raised.exception.code, "VALIDATION_ERROR")
