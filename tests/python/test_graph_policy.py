import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))

from blender_chatgpt_bridge.graph_policy import (
    check_acyclic, check_link_types, check_node_name, check_property, check_socket_value, node_rule,
)
from blender_chatgpt_bridge.protocol import BridgeError


class GraphPolicyTests(unittest.TestCase):
    def assert_rejection(self, code, function, *args):
        with self.assertRaises(BridgeError) as caught:
            function(*args)
        self.assertEqual(caught.exception.code, code)

    def test_denies_unlisted_node_and_property(self):
        for name in ("ShaderNodeTexIES", "ShaderNodeScript", "ShaderNodeOutputMaterial"):
            self.assert_rejection("NODE_TYPE_NOT_ALLOWED", node_rule, name, "world")
        rule = node_rule("ShaderNodeTexImage", "material")
        self.assert_rejection("NODE_PROPERTY_NOT_ALLOWED", check_property, rule, "filepath", "texture.png")
        check_property(rule, "projection_blend", 0.5)
        self.assert_rejection("VALIDATION_ERROR", check_property, rule, "projection_blend", 2)
        self.assert_rejection("VALIDATION_ERROR", check_node_name, "__bad")

    def test_socket_writes_follow_identifier_and_semantic_bounds(self):
        rule = node_rule("ShaderNodeBsdfPrincipled", "material")
        check_socket_value(rule, "inputs", "Roughness", 0.5)
        for value in (True, float("inf"), -0.5, 1.5):
            self.assert_rejection("VALIDATION_ERROR", check_socket_value, rule, "inputs", "Roughness", value)
        self.assert_rejection("SOCKET_NOT_FOUND", check_socket_value, rule, "inputs", "roughness", 0.5)
        self.assert_rejection("VALIDATION_ERROR", check_socket_value, rule, "inputs", "Base Color", [1, 1, 1, 2])

    def test_parameter_specific_shader_ranges(self):
        for kind, socket, low, high, invalid in (
            ("ShaderNodeBsdfPrincipled", "Anisotropic", 0, 1, 10000),
            ("ShaderNodeBsdfPrincipled", "Thin Film Thickness", 0, 10000, -10000),
            ("ShaderNodeTexNoise", "Detail", 0, 15, 10000),
            ("ShaderNodeTexVoronoi", "Detail", 0, 15, 10000),
            ("ShaderNodeTexWave", "Detail", 0, 15, 10000),
            ("ShaderNodeBsdfPrincipled", "Subsurface Scale", 0, 10000, -1),
            ("ShaderNodeBsdfPrincipled", "Weight", 0, 1, -1),
        ):
            with self.subTest(kind=kind, socket=socket):
                rule = node_rule(kind, "material")
                for valid in (low, (low + high) / 2, high):
                    check_socket_value(rule, "inputs", socket, valid)
                for bad in (low - 0.125, high + 0.125, invalid):
                    self.assert_rejection("VALIDATION_ERROR", check_socket_value, rule, "inputs", socket, bad)

    def test_signed_calculation_and_vector_domains(self):
        check_socket_value(node_rule("ShaderNodeMath", "material"), "inputs", "Value", -100)
        check_socket_value(node_rule("ShaderNodeMapping", "material"), "inputs", "Location", [-2, 0, 3])
        self.assert_rejection("VALIDATION_ERROR", check_socket_value,
                              node_rule("ShaderNodeBsdfPrincipled", "material"),
                              "inputs", "Subsurface Radius", [-1, 0, 1])
        self.assert_rejection("VALIDATION_ERROR", check_socket_value,
                              node_rule("ShaderNodeMix", "material"),
                              "inputs", "Factor_Vector", [0, 2, 1])

    def test_permitted_links_and_topology(self):
        check_link_types("RGBA", "VALUE")
        check_link_types("SHADER", "SHADER")
        self.assert_rejection("LINK_INVALID", check_link_types, "SHADER", "VALUE")
        self.assert_rejection("LINK_INVALID", check_link_types, "CUSTOM", "CUSTOM")
        check_acyclic(["A", "B", "C"], [("A", "B"), ("A", "C"), ("C", "B")])
        self.assert_rejection("GRAPH_CYCLE", check_acyclic, ["A", "B"], [("A", "B"), ("B", "A")])
        self.assert_rejection("LINK_INVALID", check_acyclic, ["A"], [("A", "B")])
