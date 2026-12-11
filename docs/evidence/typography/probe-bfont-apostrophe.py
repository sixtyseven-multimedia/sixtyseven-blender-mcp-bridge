import bpy
import hashlib
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch

signatures = {}
for codepoint in (39, 0x2019, 63):
    name = f"Glyph {codepoint}"
    dispatch("create_text", {"name": name, "text": chr(codepoint), "size": .1}, BridgeContext())
    data = bpy.data.objects[name].data
    coordinates = repr([tuple(v.co) for v in data.vertices]).encode("ascii")
    signatures[codepoint] = hashlib.sha256(coordinates).hexdigest()
    print(f"U+{codepoint:04X}: {len(data.vertices)} vertices, {len(data.polygons)} faces, {signatures[codepoint]}")
assert len(set(signatures.values())) == 3
