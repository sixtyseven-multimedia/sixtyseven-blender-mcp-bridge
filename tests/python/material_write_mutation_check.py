"""Assertion-proven, isolated material-write mutations; no working-tree writes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
REL = Path('blender_addon/blender_chatgpt_bridge/operations/materials.py')
MUTATIONS = [
    ('alpha overwrite', 'color[3] = args["alpha"]', 'color[3] = 1.0', 'test_color_alpha_emission'),
    ('RGB instead of RGBA', 'value = (*value, 1.0)', 'value = tuple(value)', 'test_color_alpha_emission'),
    ('shader by name', 'n.bl_idname == "ShaderNodeBsdfPrincipled"', 'n.name == "Principled BSDF"', 'test_color_alpha_emission'),
    ('linked input overwritten', 'if socket.is_linked:', 'if False:', 'test_preflight'),
    ('rollback skipped', 'for owner, attr, old in reversed(attempted):', 'for owner, attr, old in []:', 'test_rollback'),
    ('readback skipped', 'if not _matches(getattr(owner, attr), value):', 'if False:', 'test_rollback'),
    ('creation cleanup skipped', 'bpy.data.materials.remove(material)', 'pass', 'test_creation_cleanup'),
]

def main():
    with tempfile.TemporaryDirectory(prefix='material-write-mutations-') as temp:
        base = Path(temp)
        for folder in ('blender_addon', 'tests/python'):
            shutil.copytree(ROOT / folder, base / folder, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        target = base / REL
        original = target.read_text(encoding='utf-8')
        def run(test=None):
            # A dedicated runner reports exact failed/error test IDs, not merely exit status.
            code = """import sys, unittest
sys.path.insert(0, 'tests/python')
suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])
r = unittest.TextTestRunner(verbosity=2).run(suite)
for t, _ in r.failures: print('ASSERTION:', t.id())
for t, _ in r.errors: print('ERROR:', t.id())
print('COUNT:', r.testsRun)
sys.exit(not r.wasSuccessful())
"""
            return subprocess.run([sys.executable, '-B', '-c', code, 'test_material_write' + ('.MaterialWriteTests.' + test if test else '')], cwd=base, capture_output=True, text=True, timeout=30)
        def baseline():
            r = run()
            if r.returncode != 0 or 'COUNT: 6' not in r.stdout.splitlines():
                raise SystemExit('Baseline failed or test count changed:\n' + r.stdout + r.stderr)
        baseline()
        for label, old, new, test in MUTATIONS:
            if original.count(old) != 1:
                raise SystemExit('Mutation target missing or ambiguous: ' + label)
            target.write_text(original.replace(old, new, 1), encoding='utf-8')
            r = run(test)
            expected = 'ASSERTION: test_material_write.MaterialWriteTests.' + test
            if (r.returncode != 1 or expected not in r.stdout.splitlines()
                    or 'COUNT: 1' not in r.stdout.splitlines()
                    or any(line.startswith('ERROR:') for line in r.stdout.splitlines())):
                raise SystemExit('Mutation not proven by expected assertion: ' + label + '\n' + r.stdout + r.stderr)
            print('KILLED:', label, flush=True)
        target.write_text(original, encoding='utf-8')
        baseline()
    print('PASS: 7 isolated mutations, baseline and restored baseline')

if __name__ == '__main__':
    main()
