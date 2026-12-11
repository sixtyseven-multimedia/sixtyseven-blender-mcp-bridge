import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path.cwd()
measure = "operations/measure.py"
pairs = "geometry_pairs.py"
mutants = [
    ("M1", "E3", measure, "if determinant < 0:", "if False:"),
    ("M2", "B4", measure, "low, high = points.min(axis=0), points.max(axis=0)", 'points = np.asarray(list(_bpy().context.scene.objects[name].bound_box))\n        low, high = points.min(axis=0), points.max(axis=0)'),
    ("M3", "D7", pairs, "a0, a1 = edges(a_vertices, a_triangles)", "return pa, pb\n\n    a0, a1 = edges(a_vertices, a_triangles)"),
    ("M4", "I3", pairs, "first, second = a[ia], b[ib]", "yield ia, ib\n        continue\n        first, second = a[ia], b[ib]"),
    ("M5", "B9", measure, "if obj.hide_viewport or view_layer.objects.get(obj.name) != obj:", "if view_layer.objects.get(obj.name) != obj:"),
    ("M6", "C1", measure, "return normal / length if length else np.zeros(3)", "return -normal / length if length else np.zeros(3)"),
    ("M7", "C5", measure, "np.linalg.norm(world - point)", "np.linalg.norm(np.linalg.solve(geometry.matrix[:3, :3], world - point))"),
    ("M8", "E9", measure, 'return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)', 'return abs(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6))'),
    ("M9", "I4", measure, "if inside and not outside:", "if False:"),
    ("M10", "C7", measure, "return self.world.mean(axis=0)", "return self.world[0] * 0"),
    ("M11", "C8", measure, "return self.closed_oriented and self.signed_volume > 0", "return self.closed_oriented"),
]
blender = sys.argv[1]
results = []
with tempfile.TemporaryDirectory(dir=root / ".tmp") as work:
    for label, witness, relative, before, after in mutants:
        case = Path(work) / label
        shutil.copytree(root / "blender_addon", case / "blender_addon")
        vectors = case / "blender_tests" / "measure_vectors.py"
        vectors.parent.mkdir()
        original = (root / "blender_tests" / vectors.name).read_text(encoding="utf-8")
        vectors.write_text(original.replace("if STAGE >= 5:", "if False:"), encoding="utf-8")
        target = case / "blender_addon" / "blender_chatgpt_bridge" / relative
        source = target.read_text(encoding="utf-8")
        assert source.count(before) == 1, (label, before)
        target.write_text(source.replace(before, after), encoding="utf-8")
        output = case / "result.json"
        process = subprocess.run([blender, "--background", "--factory-startup", "--disable-autoexec",
                                  "--python-exit-code", "1", "--python", str(vectors), "--", "5", str(output)],
                                 capture_output=True, timeout=90)
        report = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
        failed = sorted({entry["msg"].split()[0].rstrip(":") for entry in report.get("failures", [])
                         if "checker exception" not in entry["msg"]})
        killed = process.returncode == 1 and report.get("total") == 62 and witness in failed
        results.append(dict(mutant=label, expected=witness, detected=killed, failing=failed,
                            vectors=report.get("total"), exit_code=process.returncode))
        print(results[-1], flush=True)
        if not killed:
            print(process.stdout.decode(errors="replace")[-1700:], process.stderr.decode(errors="replace")[-700:], flush=True)
Path(".tmp/measure-mutants.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
sys.exit(0 if all(item["detected"] for item in results) else 1)
