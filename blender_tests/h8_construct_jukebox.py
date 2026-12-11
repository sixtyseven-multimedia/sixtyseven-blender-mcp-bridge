import json
from pathlib import Path
import sys
from time import perf_counter
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.revision import mesh_revision

assert bpy.app.background and Path(bpy.data.filepath).resolve() == (root / ".tmp" / "jukebox-reference.blend").resolve()
ctx = BridgeContext()
source = bpy.context.scene.objects["Mesh"]
before = mesh_revision(source.data)
selection = {"domain": "faces", "criteria": [{"by": "extreme", "axis": "+z", "side": "max", "within_rel": 0.0005}]}
action = {"step_id": "copy_top_patch", "type": "duplicate", "delta": [0, 0, 0.02], "selection": selection}
start = perf_counter()
result = dispatch("mesh_construct", {"operation_id": "test", "expected_session_id": "00000000-0000-4000-8000-000000000001", "name": source.name, "new_name": "H8 Construction Probe",
                  "expected_mesh_revision": before, "steps": [action]}, ctx)
elapsed = round(perf_counter() - start, 6)
assert mesh_revision(source.data) == before and result["mesh_revision"] != before
assert result["changes"]["created"] == ["H8 Construction Probe"]
assert result["steps"][0]["roles"]["new_faces"] == result["steps"][0]["selected"]
record = {"object": source.name, "source_faces": len(source.data.polygons),
          "added_faces": result["steps"][0]["roles"]["new_faces"], "seconds": elapsed,
          "source_revision_preserved": True, "source_revision": before, "variant_revision": result["mesh_revision"]}
print(json.dumps(record))
(root / ".tmp" / "h8-construct-jukebox.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
