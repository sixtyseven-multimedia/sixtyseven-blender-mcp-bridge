import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))
from blender_chatgpt_bridge import budgets
from blender_chatgpt_bridge.protocol import BridgeError


def scene(objects, engine="CYCLES"):
    return SimpleNamespace(render=SimpleNamespace(engine=engine), objects=[{} for _ in range(objects)])


class RenderBudgetTests(unittest.TestCase):
    def test_small_preview_of_a_big_scene_is_not_stricter_than_the_wait_window(self):
        # Audit R04: 640x360 at 4 samples used to get a 30 s hard limit and was aborted after a finished render.
        kind, soft, hard = budgets.limits("render_preview", dict(width=640, height=360, samples=4), False, scene(3163))
        self.assertEqual(kind, "render")
        self.assertGreaterEqual(hard, 120.0)
        self.assertGreater(soft, 10.0, "scene synchronisation is part of the estimate")

    def test_hard_limit_grows_with_a_heavy_request_but_never_falls_below_the_floor(self):
        light = budgets.limits("render_preview", dict(width=128, height=128, samples=1), False, scene(1))[2]
        heavy = budgets.limits("render_preview", dict(width=2048, height=2048, samples=64), False, scene(1))[2]
        self.assertEqual(light, budgets.RENDER_HARD_FLOOR)
        self.assertGreater(heavy, light)

    def test_other_operation_classes_keep_their_limits(self):
        self.assertEqual(budgets.limits("get_object", {}, False), ("read", 2.0, 10.0))
        self.assertEqual(budgets.limits("set_transform", {}, True), ("write", 5.0, 30.0))

    def test_abort_reports_its_reason(self):
        for canceled, observed, reason in ((True, 1.0, "client_wait_expired"), (False, 500.0, "hard_limit")):
            job = SimpleNamespace(operation="render_preview", args={}, mutating=False, canceled=canceled,
                                  budget=("render", 5.0, 120.0), clock_start=monotonic() - observed, slow=False)
            token = budgets._active.set(job)
            try:
                with self.assertRaises(BridgeError) as caught:
                    budgets.check()
            finally:
                budgets._active.reset(token)
            self.assertEqual(caught.exception.code, "OPERATION_ABORTED")
            self.assertEqual(caught.exception.details["reason"], reason)


if __name__ == "__main__":
    unittest.main()
