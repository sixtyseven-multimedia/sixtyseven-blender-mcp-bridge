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

    def test_isolated_worker_rejects_crash_timeout_and_missing_output(self):
        import subprocess
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from blender_chatgpt_bridge.font_isolation import _prepare_library

        with TemporaryDirectory() as root:
            work = Path(root)
            for outcome in (subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], 0),
                            subprocess.TimeoutExpired([], 15)):
                with self.subTest(outcome=outcome), patch(
                    "blender_chatgpt_bridge.font_isolation.subprocess.run",
                    return_value=outcome if isinstance(outcome, subprocess.CompletedProcess) else None,
                    side_effect=outcome if isinstance(outcome, Exception) else None,
                ) as worker:
                    self.assert_code("FONT_UNSUPPORTED", _prepare_library, "blender", work, work/"embedded.ttf", "A", "0"*64)
                    self.assertEqual(worker.call_args.kwargs["timeout"], 15)

    def test_name_records_validate_all_platforms_and_bounded_locations(self):
        from blender_chatgpt_bridge.font_inspection import _names

        payload = "Demo".encode("utf-16-be")
        valid = struct.pack(">9H", 0, 1, 18, 3, 1, 0x409, 1, len(payload), 0) + payload
        self.assertEqual(_names(valid), {})
        for offset, invalid in ((6, 8), (8, 39), (16, 512), (14, 3)):
            candidate = bytearray(valid)
            struct.pack_into(">H", candidate, offset, invalid)
            self.assert_code("FONT_UNSUPPORTED", _names, candidate)
