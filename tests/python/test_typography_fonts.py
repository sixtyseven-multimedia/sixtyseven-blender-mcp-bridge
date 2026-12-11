"""Parser-only checks using synthetic data, without bundling fonts."""
import struct
import unittest

from test_typography import BridgeError
from blender_chatgpt_bridge.font_inspection import _coverage, inspect_font


class FontTests(unittest.TestCase):
    def assert_code(self, code, function, *args):
        with self.assertRaises(BridgeError) as error:
            function(*args)
        self.assertEqual(error.exception.code, code)

    def test_format_12_mapping_and_missing_glyph(self):
        table = struct.pack(">HHHHI", 0, 1, 3, 10, 12)
        table += struct.pack(">HHIII", 12, 0, 28, 0, 1)
        table += struct.pack(">III", 0x41, 0x43, 2)
        self.assertEqual(_coverage(table, "AC", 8), {65: 2, 67: 4})
        self.assert_code("GLYPH_MISSING", _coverage, table, "D", 8)
        self.assert_code("GLYPH_MISSING", _coverage, table, "C", 4)

    def test_bad_font_signature_and_table_bounds(self):
        for candidate in (b"", b"ttcf" + b"\0" * 8, b"OTTO" + b"\0" * 8):
            self.assert_code("FONT_UNSUPPORTED", inspect_font, candidate, "A", ".ttf")
        candidate = bytearray(b"OTTO" + b"\0" * 8)
        struct.pack_into(">H", candidate, 4, 97)
        self.assert_code("FONT_UNSUPPORTED", inspect_font, candidate, "A", ".otf")

    def test_restricted_and_bitmap_only_embedding(self):
        tags = (b"OS/2", b"cmap", b"head", b"hhea", b"hmtx", b"maxp", b"name")
        offset = 12 + len(tags) * 16
        raw = bytearray(offset + 12 * len(tags))
        struct.pack_into(">4sHHHH", raw, 0, b"OTTO", len(tags), 0, 0, 0)
        for index, tag in enumerate(tags):
            struct.pack_into(">4sIII", raw, 12 + index * 16, tag, 0, offset + 12 * index, 10)
        for fs_type in (2, 512):
            struct.pack_into(">H", raw, offset + 8, fs_type)
            self.assert_code("FONT_LICENSE_RESTRICTED", inspect_font, bytes(raw), "A", ".otf")
