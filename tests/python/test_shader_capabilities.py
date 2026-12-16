import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from collections import Counter

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[2] / "blender_addon")
)

from blender_chatgpt_bridge.shader_capabilities import (
    inspect_socket,
    inspect_node,
    value_type,
    read_bounds,
    read_value,
)
from blender_chatgpt_bridge.dispatcher import (
    OPERATIONS,
    is_mutating,
)
from blender_chatgpt_bridge.validation import (
    validate_operation_args,
    OPERATION_NAMES,
)
from blender_chatgpt_bridge.protocol import BridgeError


class Socket:
    def __init__(self):
        self.identifier = "Roughness"
        self.name = "Roughness"
        self.type = "VALUE"
        self.bl_idname = "NodeSocketFloatFactor"
        self.enabled = True
        self.is_unavailable = False
        self.is_linked = False
        self.default_value = 0.5
        self.readonly = False

        self.prop = NS(
            type="FLOAT",
            array_length=0,
            hard_min=0.0,
            hard_max=1.0,
            soft_min=0.0,
            soft_max=1.0,
            is_readonly=False,
        )

        self.bl_rna = NS(
            properties={"default_value": self.prop}
        )

    def is_property_readonly(self, name):
        return self.readonly


class ShaderCapabilitiesTests(unittest.TestCase):
    def setUp(self):
        self.socket = Socket()
        self.tree = NS(is_editable=True)
        self.material = NS(
            is_editable=True,
            node_tree=self.tree,
        )
        self.node = NS(
            bl_idname="ShaderNodeBsdfPrincipled",
            inputs=[self.socket],
            outputs=[],
        )

    def inspect(self):
        return inspect_socket(
            self.material,
            self.node,
            self.socket,
            "INPUT",
            Counter(s.identifier for s in self.node.inputs),
        )

    def test_positive_control(self):
        result = self.inspect()
        self.assertTrue(result["write_supported"])
        self.assertTrue(result["write_eligible"])
        self.assertTrue(result["readable"])
        self.assertEqual(result["value"], 0.5)
        self.assertEqual(result["value_type"], "FLOAT")
        self.assertIsNone(result["blocked_reason"])

    def test_state_counterprobes(self):
        cases = [
            (self.socket, "is_linked", True,
             "SOCKET_LINKED_OR_UNKNOWN"),
            (self.socket, "is_linked", None,
             "SOCKET_LINKED_OR_UNKNOWN"),
            (self.socket, "enabled", False,
             "SOCKET_UNAVAILABLE"),
            (self.socket, "is_unavailable", True,
             "SOCKET_UNAVAILABLE"),
            (self.socket, "is_unavailable", None,
             "SOCKET_UNAVAILABLE"),
            (self.socket, "readonly", True,
             "RNA_READONLY_OR_UNKNOWN"),
            (self.socket.prop, "is_readonly", True,
             "RNA_READONLY_OR_UNKNOWN"),
            (self.material, "is_editable", False,
             "MATERIAL_NOT_EDITABLE"),
            (self.tree, "is_editable", False,
             "NODE_TREE_NOT_EDITABLE"),
            (self.node, "bl_idname", "ShaderNodeUnknown",
             "UNSUPPORTED_CAPABILITY"),
            (self.socket, "default_value", float("nan"),
             "VALUE_NOT_READABLE"),
        ]

        for obj, attr, value, reason in cases:
            with self.subTest(attribute=attr, reason=reason):
                self.assertTrue(
                    self.inspect()["write_eligible"]
                )
                original = getattr(obj, attr)
                try:
                    setattr(obj, attr, value)
                    result = self.inspect()
                    self.assertFalse(result["write_eligible"])
                    self.assertEqual(
                        result["blocked_reason"], reason
                    )
                finally:
                    setattr(obj, attr, original)

                self.assertTrue(
                    self.inspect()["write_eligible"]
                )

    def test_unknown_rna_readonly(self):
        self.assertTrue(self.inspect()["write_eligible"])

        self.socket.prop.is_readonly = None
        result = self.inspect()
        self.assertFalse(result["write_eligible"])
        self.assertEqual(
            result["blocked_reason"],
            "RNA_READONLY_OR_UNKNOWN"
        )

    def test_missing_rna_readonly(self):
        self.assertTrue(self.inspect()["write_eligible"])

        del self.socket.prop.is_readonly
        result = self.inspect()
        self.assertFalse(result["write_eligible"])
        self.assertEqual(
            result["blocked_reason"],
            "RNA_READONLY_OR_UNKNOWN"
        )

    def test_unknown_rna_type(self):
        self.assertTrue(self.inspect()["write_eligible"])

        self.socket.prop.type = None
        result = self.inspect()
        self.assertFalse(result["write_eligible"])
        self.assertEqual(result["value_type"], "UNSUPPORTED")

    def test_missing_rna_type(self):
        self.assertTrue(self.inspect()["write_eligible"])

        del self.socket.prop.type
        result = self.inspect()
        self.assertFalse(result["write_eligible"])
        self.assertEqual(result["value_type"], "UNSUPPORTED")

    def test_material_addressing(self):
        from unittest.mock import patch
        from blender_chatgpt_bridge.operations import material_inspection

        class Materials(list):
            def get(self, name):
                return next(
                    (m for m in self if m.name == name),
                    None
                )

        local = NS(name="Test", library=None)
        linked = NS(name="Test", library=NS(filepath="library.blend"))
        other = NS(name="Other", library=None)

        materials = Materials([local, other])
        bpy = NS(data=NS(materials=materials))

        with patch.object(material_inspection, "_bpy", return_value=bpy):
            self.assertIs(
                material_inspection._material("Test"),
                local
            )

            with self.assertRaises(BridgeError):
                material_inspection._material("Missing")

            materials.append(linked)

            with self.assertRaises(BridgeError):
                material_inspection._material("Test")

            materials.remove(local)

            self.assertIs(
                material_inspection._material("Test"),
                linked
            )

    def test_duplicate_identifier(self):
        self.assertTrue(self.inspect()["write_eligible"])
        self.node.inputs.append(Socket())

        results = inspect_node(self.material, self.node)

        self.assertEqual(len(results), 2)
        for result in results:
            self.assertFalse(result["write_eligible"])
            self.assertEqual(
                result["blocked_reason"],
                "AMBIGUOUS_IDENTIFIER"
            )

    def test_empty_identifier(self):
        self.socket.identifier = ""
        result = self.inspect()
        self.assertFalse(result["write_eligible"])
        self.assertEqual(
            result["blocked_reason"],
            "AMBIGUOUS_IDENTIFIER"
        )

    def test_missing_default_property(self):
        self.socket.bl_rna.properties.clear()
        result = self.inspect()
        self.assertFalse(result["write_eligible"])
        self.assertFalse(result["readable"])
        self.assertIsNone(result["value"])
        self.assertEqual(
            result["blocked_reason"],
            "NO_DEFAULT_VALUE"
        )

    def test_output_support(self):
        self.socket.identifier = "Value"
        self.node.bl_idname = "ShaderNodeValue"

        def check():
            return inspect_socket(
                self.material,
                self.node,
                self.socket,
                "OUTPUT",
                Counter({"Value": 1}),
            )

        self.assertTrue(check()["write_eligible"])

        self.node.bl_idname = "ShaderNodeTexNoise"
        self.assertFalse(check()["write_supported"])
        self.assertFalse(check()["write_eligible"])
        self.assertEqual(
            check()["blocked_reason"],
            "UNSUPPORTED_CAPABILITY"
        )

    def test_input_policy(self):
        from blender_chatgpt_bridge.shader_capabilities import (
            SUPPORTED_INPUT_TYPES,
            bridge_support,
            node_capability,
        )

        expected = {
            "ShaderNodeBsdfPrincipled",
            "ShaderNodeBsdfDiffuse",
            "ShaderNodeBsdfGlass",
            "ShaderNodeBsdfTransparent",
            "ShaderNodeBsdfRefraction",
            "ShaderNodeEmission",
            "ShaderNodeMixShader",
            "ShaderNodeMix",
            "ShaderNodeMath",
            "ShaderNodeVectorMath",
            "ShaderNodeTexNoise",
        }

        self.assertEqual(SUPPORTED_INPUT_TYPES, expected)

        denied = {
            "ShaderNodeValue",
            "ShaderNodeRGB",
            "ShaderNodeTexImage",
            "ShaderNodeGroup",
            "ShaderNodeOutputMaterial",
            "ShaderNodeUnknown",
        }

        for node in sorted(expected | denied):
            with self.subTest(node=node):
                allowed = node in expected

                self.assertIs(
                    node_capability(node)["input_write_supported"],
                    allowed,
                )

                self.assertIs(
                    bridge_support(
                        node, "INPUT", "Test", "FLOAT"
                    ),
                    allowed,
                )

                self.assertFalse(
                    bridge_support(
                        node, "INPUT", "Test", "SHADER"
                    )
                )

                self.assertFalse(
                    bridge_support(
                        node, "INPUT", "Test", "UNSUPPORTED"
                    )
                )

                self.assertFalse(
                    bridge_support(
                        node, "SIDEWAYS", "Test", "FLOAT"
                    )
                )

    def test_output_policy(self):
        from blender_chatgpt_bridge.shader_capabilities import (
            bridge_support,
        )

        cases = [
            ("ShaderNodeValue", "Value", "FLOAT", True),
            ("ShaderNodeRGB", "Color", "COLOR", True),
            ("ShaderNodeValue", "Color", "FLOAT", False),
            ("ShaderNodeRGB", "Value", "COLOR", False),
            ("ShaderNodeTexNoise", "Value", "FLOAT", False),
            ("ShaderNodeValue", "Value", "UNSUPPORTED", False),
        ]

        for node, identifier, kind, expected in cases:
            with self.subTest(
                node=node, identifier=identifier, kind=kind
            ):
                self.assertIs(
                    bridge_support(
                        node, "OUTPUT", identifier, kind
                    ),
                    expected,
                )

    def test_unicode_value_limits(self):
        for kind in ("STRING", "ENUM"):
            cases = [
                ("A" * 4096, True),
                ("A" * 4097, False),
                ("\u00e4" * 4096, True),
                ("\U0001f415" * 2048, True),
                ("\U0001f415" * 2049, False),
                ("A" * 4094 + "\U0001f415", True),
                ("A" * 4095 + "\U0001f415", False),
                ("", True),
            ]

            for value, expected in cases:
                with self.subTest(
                    kind=kind,
                    codepoints=len(value),
                    expected=expected,
                ):
                    self.socket.default_value = value

                    self.assertEqual(
                        read_value(self.socket, kind),
                        (
                            expected,
                            value if expected else None,
                        ),
                    )

    def test_value_categories(self):
        cases = [
            ("VALUE", "FLOAT", 0, "FLOAT", 0.5),
            ("INT", "INT", 0, "INTEGER", 3),
            ("BOOLEAN", "BOOLEAN", 0, "BOOLEAN", False),
            ("VECTOR", "FLOAT", 3, "VECTOR", [1, 2, 3]),
            ("RGBA", "FLOAT", 4, "COLOR", [2, 0, 0, 1]),
            ("STRING", "STRING", 0, "STRING", "test"),
            ("MENU", "ENUM", 0, "ENUM", "OPTION"),
        ]

        for kind, rna, length, expected, value in cases:
            with self.subTest(kind=kind):
                self.socket.type = kind
                self.socket.prop.type = rna
                self.socket.prop.array_length = length
                self.socket.default_value = value

                result = value_type(
                    self.socket, self.socket.prop
                )
                self.assertEqual(result, expected)
                self.assertEqual(
                    read_value(self.socket, result),
                    (True, value)
                )

    def test_unknown_types_and_bounds(self):
        self.socket.type = "ROTATION"
        self.assertEqual(
            value_type(self.socket, self.socket.prop),
            "UNSUPPORTED"
        )
        self.assertFalse(self.inspect()["write_eligible"])

        bounds = read_bounds(NS(type="FLOAT"), "FLOAT")
        self.assertTrue(
            all(value is None for value in bounds.values())
        )

    def test_hard_and_soft_bounds(self):
        self.socket.prop.hard_max = 1000.0
        self.socket.prop.soft_max = 1.0

        result = self.inspect()["constraints"]
        self.assertEqual(result["hard_max"], 1000.0)
        self.assertEqual(result["soft_max"], 1.0)

    def test_registry(self):
        self.assertEqual(len(OPERATIONS), 75)
        self.assertEqual(set(OPERATIONS), OPERATION_NAMES)

        for operation in (
            "list_shader_capabilities",
            "get_shader_capabilities",
        ):
            self.assertIn(operation, OPERATIONS)
            self.assertFalse(is_mutating(operation))

    def test_validation(self):
        operation = "list_shader_capabilities"
        self.assertEqual(
            validate_operation_args(operation, {}),
            {"offset": 0, "limit": 8}
        )

        for bad in (
            {"limit": 0},
            {"limit": 17},
            {"offset": -1},
            {"offset": True},
            {"offset": 100001},
            {"limit": None},
            {"extra": 1},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(BridgeError):
                    validate_operation_args(operation, bad)

        operation = "get_shader_capabilities"

        self.assertEqual(
            validate_operation_args(
                operation,
                {"material_name": "M", "node_name": "N"}
            ),
            {
                "material_name": "M",
                "node_name": "N",
                "offset": 0,
                "limit": 8,
            }
        )

        for bad in (
            {},
            {"material_name": "M"},
            {"node_name": "N"},
            {"material_name": "M", "node_name": ""},
            {"material_name": "M", "node_name": "N", "value": 1},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(BridgeError):
                    validate_operation_args(operation, bad)


if __name__ == "__main__":
    unittest.main()
