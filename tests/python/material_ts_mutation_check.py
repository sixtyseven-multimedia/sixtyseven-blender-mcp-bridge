"""Run isolated TypeScript mutations; never edit the working source tree."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MUTATIONS = [
    ('catalog substitution', 'src/tools/objects.ts', 'name: "blender_get_object"', 'name: "blender_get_object_mutant"', 'preserves the exact baseline catalog'),
    ('read-only flag', 'src/tools/materials.ts', 'annotations: readOnlyAnnotations, readOnly: true, text: () => "List materials."', 'annotations: readOnlyAnnotations, readOnly: false, text: () => "List materials."', 'registers exactly three distinct read-only tools'),
    ('invalid input accepted', 'src/bridge/material-inspection-schemas.ts', 'limit: z.number().int().min(1).max(16)', 'limit: z.number().int().min(0).max(16)', 'validates exact inputs and defaults'),
    ('invalid output accepted', 'src/bridge/material-inspection-schemas.ts', 'users:z.number().int()', 'users:z.union([z.number().int(),z.string()])', 'validates material output shapes'),
]

def run(work):
    report = work / 'mutation-report.json'
    report.unlink(missing_ok=True)
    p = subprocess.run(['node', str(ROOT/'node_modules/vitest/vitest.mjs'), 'run', 'tests/unit/material-inspection.test.ts', '--reporter=json', '--outputFile='+str(report)], cwd=work, capture_output=True, text=True, timeout=90)
    if not report.exists():
        raise RuntimeError('No test report: '+p.stdout+p.stderr)
    import json
    data=json.loads(report.read_text(encoding='utf-8'))
    results=[a for f in data['testResults'] for a in f['assertionResults']]
    if len(results)!=4 or any(a['status'] not in ('passed','failed') for a in results):
        raise RuntimeError('Expected four executed tests: '+str(results))
    return p.returncode, results

def baseline(work):
    code, results=run(work)
    if code or any(a['status']!='passed' for a in results):
        raise RuntimeError('Baseline failed: '+str(results))

with tempfile.TemporaryDirectory(prefix='material-ts-mutations-', dir=ROOT) as tmp:
    work=Path(tmp)
    for folder in ('src','tests'):
        shutil.copytree(ROOT/folder,work/folder)
    for name in ('package.json','tsconfig.json'):
        shutil.copy2(ROOT/name,work/name)
    baseline(work)
    print('PASS: baseline (4 tests)',flush=True)
    for label, file, old, new, target in MUTATIONS:
        path=work/file
        original=path.read_bytes()
        old,new=old.encode(),new.encode()
        if original.count(old)!=1:
            raise RuntimeError('Mutation anchor missing or ambiguous: '+label)
        try:
            path.write_bytes(original.replace(old,new,1))
            code,results=run(work)
            failed=[a for a in results if a['status']=='failed']
            if code!=1 or len(failed)!=1 or failed[0]['title']!=target or not any('AssertionError' in str(m) for m in failed[0].get('failureMessages',[])):
                raise RuntimeError('Mutation not killed by intended assertion: '+label+' '+str(results))
            print('KILLED: '+label,flush=True)
        finally:
            path.write_bytes(original)
    baseline(work)
    print('PASS: 4 isolated TypeScript mutations and restored baseline',flush=True)
