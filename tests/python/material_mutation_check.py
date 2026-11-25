"""Isolated source mutations; never edit the working implementation."""
import pathlib, shutil, subprocess, sys, tempfile
root=pathlib.Path(__file__).resolve().parents[2]
rel=pathlib.Path('blender_addon/blender_chatgpt_bridge/operations/material_inspection.py')
mutations=[('inventory omission','page = _page(materials, args)','page = _page(materials[1:], args)'),('constant revision','return payload, revision','return payload, "0"*64'),('unstable revision','return payload, revision','return payload, __import__("uuid").uuid4().hex*2'),('name selection',"n['type'] == 'ShaderNodeBsdfPrincipled'","n['name'] == 'Principled BSDF'"),('read mutation',"state, revision = _state(m)","m.diffuse_color = [0,0,0,1]\n    state, revision = _state(m)"),('wrong error',"'MATERIAL_NOT_FOUND'","'VALIDATION_ERROR'"),('stalled offset','next_offset=end if','next_offset=offset if'),('links omitted','state[args[\'domain\']]','([] if args[\'domain\']==\'links\' else state[args[\'domain\']])'),('wrong shader color',"value = _value(getattr(s, 'default_value', None))","value = [1,0,0,1] if s.name == 'Base Color' else _value(getattr(s, 'default_value', None))")]
with tempfile.TemporaryDirectory() as temp:
    base=pathlib.Path(temp)
    for folder in ('blender_addon','tests/python'): shutil.copytree(root/folder,base/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    target=base/rel; original=target.read_text(encoding='utf-8')
    def run(): return subprocess.run([sys.executable,'-m','unittest','discover','-s','tests/python','-v'],cwd=base,capture_output=True,text=True,timeout=30)
    baseline=run()
    if baseline.returncode: raise SystemExit(baseline.stderr)
    for label,old,new in mutations:
        if old not in original: raise SystemExit('Mutation target missing: '+label)
        target.write_text(original.replace(old,new,1),encoding='utf-8')
        shutil.rmtree(target.parent/'__pycache__',ignore_errors=True)
        r=run()
        if r.returncode!=1 or 'FAIL: test_' not in r.stderr or 'ImportError' in r.stderr: raise SystemExit('Mutation not proven by assertion: '+label+'\n'+r.stderr)
        print('KILLED:',label)
    target.write_text(original,encoding='utf-8'); shutil.rmtree(target.parent/'__pycache__',ignore_errors=True)
    if run().returncode: raise SystemExit('Restored baseline failed')
print('PASS: isolated mutations and restored baseline')
