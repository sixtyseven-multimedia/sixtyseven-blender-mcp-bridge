from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))

from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.svg_preflight import MAX_BYTES, MAX_SEGMENTS, preflight
from blender_chatgpt_bridge.typography_validation import validate


class TypographyTests(unittest.TestCase):
    def assert_rejected(self, candidate, code):
        with self.assertRaises(BridgeError) as error:
            preflight(candidate)
        self.assertEqual(error.exception.code, code)

    def test_resource_references_and_active_content(self):
        for candidate in (
            b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///test">]><svg>&x;</svg>',
            b'<svg><use href="file:///test"/></svg>',
            b'<svg><image href="https://invalid.test/x"/></svg>',
            b'<svg><script/></svg>', b'<svg><foreignObject/></svg>',
            b'<svg><g style="fill:url(file:///test)"/></svg>',
            b'<svg xmlns:x="urn:foreign"><x:path d="M0 0 L1 1"/></svg>',
            b'<svg><path d="M0 0L1 1" onclick="x"/></svg>',
        ):
            with self.subTest(candidate=candidate):
                with self.assertRaises(BridgeError) as error:
                    preflight(candidate)
                self.assertIn(error.exception.code, {"SVG_UNSAFE_CONTENT", "SVG_UNSUPPORTED_ELEMENT"})

    def test_only_supported_geometry_is_reserialized(self):
        svg = b'\xef\xbb\xbf<svg viewBox="0 0 96 48"><title>Discarded</title><g fill-rule="evenodd"><path id="ignored" d="M0 0 L96 48"/></g></svg>'
        result = preflight(svg)
        self.assertEqual(result.shape_rules, ("evenodd",))
        self.assertAlmostEqual(result.geometry_scale, 90 / 96)
        self.assertAlmostEqual(result.origin_m[1], .0127)
        self.assertNotIn(b"viewBox", result.xml)
        self.assertIn(b'd="M0 0 L96 48"', result.xml)
        self.assertNotIn(b"Discarded", result.xml)
        self.assertNotIn(b"ignored", result.xml)
        self.assert_rejected(b'<svg><line stroke="red"/></svg>', "SVG_UNSUPPORTED_ELEMENT")
        self.assert_rejected(b'<svg><path d="M0 0 C1 1"/></svg>', "SVG_PARSE_ERROR")
        self.assert_rejected(b'<svg><path d="M0 0 L1e99 1"/></svg>', "SVG_TOO_COMPLEX")
        self.assert_rejected(b'<svg>\xff</svg>', "SVG_PARSE_ERROR")

    def test_structural_limits(self):
        svg = lambda inner: b"<svg>" + inner + b"</svg>"
        shape = b'<path d="M0 0 L1 1"/>'
        self.assertEqual(preflight(svg(shape * 64)).paths, 64)
        self.assert_rejected(svg(shape * 65), "SVG_TOO_COMPLEX")
        self.assert_rejected(svg(b"<g/>" * 256), "SVG_TOO_COMPLEX")
        self.assert_rejected(svg(b"<g>" * 9 + shape + b"</g>" * 9), "SVG_TOO_COMPLEX")
        self.assert_rejected(svg(shape + b" " * MAX_BYTES), "SVG_TOO_COMPLEX")
        command = b'<path d="M0 0' + b" L1 1" * 1499
        self.assertEqual(preflight(svg((command + b'"/>') * 2)).segments, MAX_SEGMENTS)
        self.assert_rejected(svg(command + b'"/>' + command + b' L1 1"/>'), "SVG_TOO_COMPLEX")

    def test_normalization_and_text_limits(self):
        args = {"name": "Text", "text": "Cafe\u0301"}
        self.assertEqual(validate("create_text", args)["text"], "Café")
        self.assertEqual(len(validate("create_text", dict(args, text="x" * 64))["text"]), 64)
        for text, code in (("x" * 65, "TEXT_TOO_LONG"), ("A\nB", "TEXT_INVALID"), ("\ud800", "TEXT_INVALID")):
            with self.subTest(code=code), self.assertRaises(BridgeError) as outcome:
                validate("create_text", dict(args, text=text))
            self.assertEqual(outcome.exception.code, code)
        with self.assertRaises(BridgeError):
            validate("create_text", dict(args, extrude=.01, bevel_depth=.00501))


if __name__ == "__main__":
    unittest.main()
