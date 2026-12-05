"""Check the TypeScript and Python field vocabulary independently of Blender."""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.h8_fields import H8_FIELDS


class FieldVocabularyTests(unittest.TestCase):
    def test_typescript_mirror(self):
        source = ROOT / "src/bridge/h8-fields.ts"
        if not source.exists() and not (ROOT / "package.json").exists():
            self.skipTest("Partial Blender-only mutation fixture")
        literal = source.read_text(encoding="utf-8-sig").split("H8_FIELDS = ", 1)[1].split(" as const", 1)[0]
        self.assertEqual(json.loads(re.sub(r"(?m)^(\s*)(\w+):", r'\1"\2":', literal)), H8_FIELDS)
