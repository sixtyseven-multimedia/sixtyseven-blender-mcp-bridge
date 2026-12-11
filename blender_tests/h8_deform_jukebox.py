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
selection = {"domain": "vertices", "criteria": [{"by": "extreme", "axis": "+z", "side": "max", "within_rel": 0.03}]}
action = {"step_id": "raise_top", "type": "translate", "delta": [0, 0, 0.005], "selection": selection}
start = perf_counter()
result = dispatch("mesh_deform", {"operation_id": "test", "expected_session_id": "00000000-0000-4000-8000-000000000001", "name": source.name, "new_name": "H8 Deformation Probe",
                  "expected_mesh_revision": before, "steps": [action]}, ctx)
elapsed = round(perf_counter() - start, 6)
assert mesh_revision(source.data) == before and result["mesh_revision"] != before
assert result["changes"]["created"] == ["H8 Deformation Probe"]
assert result["steps"][0]["affected"] > 0
record = {"object": source.name, "faces": len(source.data.polygons), "vertices": len(source.data.vertices),
          "affected": result["steps"][0]["affected"], "seconds": elapsed, "source_revision_preserved": True,
          "source_revision": before, "variant_revision": result["mesh_revision"]}
print(json.dumps(record))
(root / ".tmp" / "h8-deform-jukebox.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
