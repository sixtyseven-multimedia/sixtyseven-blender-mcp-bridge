"""Focused boundaries for the B1 contour and volume guards."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.operations import typography as typo
from blender_chatgpt_bridge.protocol import BridgeError


def ring(coords, cyclic=True):
    points = []
    for position in coords:
        point = Vector((*position, 0))
        points.append(SimpleNamespace(co=point, handle_left=point, handle_right=point,
                                      handle_left_type="VECTOR", handle_right_type="VECTOR"))
    return SimpleNamespace(bezier_points=points, use_cyclic_u=cyclic)


class Guards(unittest.TestCase):
    def rejected(self, code, message, fn, *args):
        with self.assertRaises(BridgeError) as caught:
            fn(*args)
        self.assertEqual(caught.exception.code, code)
        self.assertIn(message, caught.exception.message)

    def test_require_closed_nonempty_ring(self):
        for shape in (ring([(0, 0), (1, 0), (0, 1)], False), ring([(0, 0), (1, 0)])):
            self.rejected("SVG_UNSUPPORTED_ELEMENT", "must close", typo._flat_svg_ring, shape)

    def test_area_and_coincident_points(self):
        self.rejected("SVG_UNSUPPORTED_ELEMENT", "no reliable area", typo._check_svg_rings,
                      [ring([(0, 0), (1, 0), (2, 0)])])
        self.rejected("SVG_UNSUPPORTED_ELEMENT", "coincident points", typo._check_svg_rings,
                      [ring([(0, 0), (0, 0), (1, 0), (0, 1)])])

    def test_contour_clearance(self):
        left = ring([(0, 0), (1, 0), (1, 1), (0, 1)])
        close = ring([(1.00001, .1), (2, .1), (2, .9), (1.00001, .9)])
        far = ring([(1.001, .1), (2, .1), (2, .9), (1.001, .9)])
        self.rejected("SVG_UNSUPPORTED_ELEMENT", "approach too closely", typo._check_svg_rings, [left, close])
        typo._check_svg_rings([left, far])

    def test_cubic_hull_and_recursion(self):
        shape = ring([(0, 0), (1, 0), (0, 1)])
        shape.bezier_points[0].handle_right_type = "FREE"
        shape.bezier_points[0].handle_right = Vector((.25, .6, 0))
        shape.bezier_points[1].handle_left = Vector((.75, .6, 0))
        result, _ = typo._flat_svg_ring(shape)
        self.assertGreater(len(result), 3)
        self.assertGreater(max(p.y for p in result[1:-2]), .4)
        with patch.object(typo, "_SVG_MAX_SUBDIVISIONS", 0):
            self.rejected("SVG_UNSUPPORTED_ELEMENT", "required tolerance", typo._flat_svg_ring, shape)
        with patch.object(typo, "_SVG_MAX_RING_POINTS", 2):
            self.rejected("SVG_TOO_COMPLEX", "contour validation budget", typo._flat_svg_ring, shape)

    def test_sweep_budgets(self):
        square = ring([(0, 0), (1, 0), (1, 1), (0, 1)])
        with patch.object(typo, "_SVG_MAX_SWEEP_EDGES", 3):
            self.rejected("SVG_TOO_COMPLEX", "contour validation budget", typo._check_svg_rings, [square])
        with patch.object(typo, "_SVG_MAX_SWEEP_PAIRS", 0):
            self.rejected("SVG_TOO_COMPLEX", "intersection validation budget", typo._check_svg_rings, [square])
        self.assertEqual((typo._SVG_MAX_RING_POINTS, typo._SVG_MAX_SWEEP_EDGES, typo._SVG_MAX_SWEEP_PAIRS,
                          typo._SVG_MAX_SUBDIVISIONS), (16384, 32768, 300000, 12))

    def test_relative_and_absolute_volume_floor(self):
        fn = typo._check_extrusion_volume
        for volume, span in ((float("nan"), (1, 1, 1)), (float("inf"), (1, 1, 1)),
                             (5e-19, (1e-4, 1e-4, 1e-4)), (1e-11, (1, 1, 1))):
            self.rejected("GEOMETRY_REJECTED", "positive manifold volume", fn, volume, span)
        fn(1.1e-10, (1, 1, 1))
        fn(1.1e-18, (1e-4, 1e-4, 1e-4))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Guards)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise RuntimeError("Typography guard checks failed")
