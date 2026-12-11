"""Regression probes for runtime guards isolated from transport prevalidation."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))
from blender_chatgpt_bridge import graph_engine, graph_policy
from blender_chatgpt_bridge.graph_codec import graph_revision
from blender_chatgpt_bridge.path_sandbox import SafeReadResolver
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.texture_headers import inspect_header


class Graph:
    def __init__(self):
        self.state = {"nodes": [], "links": []}
        self.touched = False

    def snapshot(self):
        return self.state

    def prepare(self, _ops):
        self.touched = True
        return ()


class RuntimeGuards(unittest.TestCase):
    def assert_code(self, code, call):
        with self.assertRaises(BridgeError) as caught:
            call()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_revision_verifies_silent_bad_undo(self):
        graph = Graph()
        before = graph_revision(graph.state)

        def apply():
            graph.state["nodes"].append({"name": "Changed"})
            raise ValueError("injected partial write")

        with patch.object(graph, "prepare", return_value=[graph_engine.GraphEdit(apply, lambda: None)]):
            error = self.assert_code("ROLLBACK_INCOMPLETE", lambda: graph_engine.run_graph_patch(
                graph, [{"op": "set_node"}], expected_revision=before))
        info = error.details["inspect"]
        self.assertEqual(info["failed_undo_steps"], [])
        self.assertEqual(info["revision_before"], before)
        self.assertNotEqual(info["current_revision"], before)

    def test_property_pattern_consumes_whole_input(self):
        rule = graph_policy.node_rule("ShaderNodeUVMap", "material")
        graph_policy.check_property(rule, "uv_map", "Surface UV")
        self.assert_code("VALIDATION_ERROR", lambda: graph_policy.check_property(rule, "uv_map", "Surface UV!"))
        self.assert_code("VALIDATION_ERROR", lambda: graph_policy.check_property(rule, "uv_map", "u" * 64))

    def test_cleanup_attempts_remaining_owned_data(self):
        from types import SimpleNamespace
        from blender_chatgpt_bridge.operations.material_preview import cleanup_scene

        attempted = []
        def scene_fails(name):
            attempted.append(name)
            raise RuntimeError("injected scene removal failure")

        groups = SimpleNamespace(remove=attempted.append)
        error = self.assert_code("RENDER_FAILED", lambda: cleanup_scene(
            SimpleNamespace(remove=scene_fails), "scene", [(groups, "mesh"), (groups, "object")]))
        self.assertEqual(attempted, ["scene", "object", "mesh"])
        self.assertEqual(error.details["cleanup_failures"], 1)

    def test_patch_bytes(self):
        graph = Graph()
        from blender_chatgpt_bridge.graph_validation import validate_operation

        operation = {"op": "set_interface", "interface_items": [
            {"name": f"Calibration parameter {index:02} " + "x" * 28,
             "socket_type": "float", "in_out": "input",
             "default_number": 0.123456789, "minimum": 0, "maximum": 1}
            for index in range(64)
        ]}
        validate_operation(operation)
        serialized = len(json.dumps(operation, separators=(",", ":"), ensure_ascii=False).encode())
        fit = (graph_engine.MAX_PATCH_BYTES - 1) // (serialized + 1)
        self.assertLess(fit + 1, graph_engine.MAX_OPERATIONS)
        before = graph_revision(graph.state)
        self.assert_code("BUDGET_EXCEEDED", lambda: graph_engine.run_graph_patch(
            graph, [operation] * (fit + 1), expected_revision=before))
        self.assertFalse(graph.touched)
        graph_engine.run_graph_patch(graph, [operation] * fit, expected_revision=before)
        self.assertTrue(graph.touched)

    def test_operation_count_before_preparation(self):
        graph = Graph()
        before = graph_revision(graph.state)
        self.assert_code("GRAPH_LIMIT_EXCEEDED", lambda: graph_engine.run_graph_patch(
            graph, [{"op": "set_node"}] * 129, expected_revision=before))
        self.assertFalse(graph.touched)
        graph_engine.run_graph_patch(graph, [{"op": "set_node"}] * 128, expected_revision=before)
        self.assertTrue(graph.touched)

    def test_edge_length_independent_of_pixel_area(self):
        import struct
        from blender_chatgpt_bridge.texture_headers import enforce_limits, Header

        def png_header(width, height):
            return b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0) + b"\0" * 4

        self.assertEqual(inspect_header(".png", png_header(8192, 1)).width, 8192)
        self.assert_code("BUDGET_EXCEEDED", lambda: inspect_header(".png", png_header(8193, 1)))
        enforce_limits(Header(16384, 1, 3, 32), True)
        self.assert_code("BUDGET_EXCEEDED", lambda: enforce_limits(Header(1, 16385, 3, 32), True))

    def test_pixel_area_independent_of_edge(self):
        def hdr(width, height):
            return f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {height} +X {width}\n".encode()

        accepted = inspect_header(".hdr", hdr(16384, 16357))
        self.assertEqual(accepted.width * accepted.height, 267993088)
        self.assert_code("BUDGET_EXCEEDED", lambda: inspect_header(".hdr", hdr(16384, 16358)))

    def test_oversize_refused_before_read(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "textures"
            folder.mkdir()
            (folder / "test.png").write_bytes(b"abcd")
            resolver = SafeReadResolver(work)
            args = {"directory": "textures", "suffixes": {".png"}}
            with patch.object(resolver, "_opened_path", side_effect=AssertionError("oversize reached next stage")):
                self.assert_code("BUDGET_EXCEEDED", lambda: resolver.read("textures/test.png", max_bytes=3, **args))
            self.assertEqual(resolver.read("textures/test.png", max_bytes=4, **args)[1], b"abcd")

    def test_containment_stages_independently(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            directory = root / "textures"
            directory.mkdir()
            inside = directory / "test.png"
            inside.write_bytes(b"inside")
            outside = root / "test.png"
            outside.write_bytes(b"outside")
            resolver = SafeReadResolver(work)
            args = {"directory": "textures", "suffixes": {".png"}}
            inside = resolver.root / 'textures' / inside.name
            outside = outside.resolve()
            implementation = Path.resolve

            def resolved(path, *a, **kw):
                return outside if path == inside else implementation(path, *a, **kw)

            with patch.object(Path, "resolve", resolved):
                self.assert_code("PATH_OUTSIDE_PROJECT_ROOT", lambda: resolver.resolve("textures/test.png", **args))
            with patch.object(resolver, "_opened_path", return_value=outside):
                self.assert_code("PATH_OUTSIDE_PROJECT_ROOT", lambda: resolver.read("textures/test.png", max_bytes=32, **args))
            with patch.object(resolver, "resolve", return_value=outside):
                self.assert_code("PATH_OUTSIDE_PROJECT_ROOT", lambda: resolver.read("textures/test.png", max_bytes=32, **args))


if __name__ == "__main__":
    unittest.main()
