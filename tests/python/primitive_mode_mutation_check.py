"""Isolated mutations of the create_primitive mode guard; no working-tree writes.

Default: unit level, no Blender needed. With --blender (requires BLENDER_BIN) every
mutant also has to fail the real Blender runtime regression.

A mutant counts as killed only on the exact expected evidence:
  unit     exit code 1, no errors, and exactly the expected set of
           (mode, name_conflict, assertion message) from the one expected test
  runtime  exit code 1, no access violation, exactly one exception line equal to the
           expected assertion, and exactly the expected sections passed before it
Any other failure (foreign assertion, partial or additional failures, error, abort,
crash) is NOT a kill. Decoy mutants run through the same pipeline on every
invocation to demonstrate that.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REL = Path('blender_addon/blender_chatgpt_bridge/operations/objects.py')
RUNTIME = 'tests/python/blender_primitive_mode_runtime.py'
RUNTIME_PASS = 'PASS: PRIMITIVE MODE RUNTIME REGRESSION'
CRASH_MARKER = 'EXCEPTION_ACCESS_VIOLATION'
EXPECTED_EXIT = 1
REJECTS = 'test_rejects_every_non_object_mode_without_side_effects'
CREATES = 'test_object_mode_creates'

CONDITION = 'if bpy.context.mode != "OBJECT":'
RAISE = 'raise BridgeError("VALIDATION_ERROR", "create_primitive requires Object Mode.", status=409)'
GUARD = f'    {CONDITION}\n        {RAISE}\n'
COLLECTION = '    collection = _collection(args.get("collection_name"))\n'

# Deliberately spelled out instead of imported from the unit test: the expectation
# must not move when the test changes.
ALL_MODES = (
    'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_TEXT', 'EDIT_ARMATURE',
    'EDIT_METABALL', 'EDIT_LATTICE', 'POSE', 'SCULPT', 'PAINT_VERTEX',
    'PAINT_WEIGHT', 'PAINT_TEXTURE', 'PARTICLE', 'PAINT_GREASE_PENCIL',
    'UNKNOWN_FUTURE_MODE',
)
NON_EDIT_MODES = (
    'POSE', 'SCULPT', 'PAINT_VERTEX', 'PAINT_WEIGHT', 'PAINT_TEXTURE', 'PARTICLE',
    'PAINT_GREASE_PENCIL', 'UNKNOWN_FUTURE_MODE',
)
SECTION_COUNTERPROBE = 'PASS: reproduced Edit Mode counterprobe leaves the user object intact'
SECTION_EDIT_MODE = 'PASS: all 7 primitive types rejected in Edit Mode'
SECTION_OTHER_MODES = 'PASS: 11 further modes rejected, compared state unchanged'


def rejects(modes, message):
    return (REJECTS, [(mode, conflict, 'AssertionError: ' + message)
                      for mode in modes for conflict in ('error', 'unique')])


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise SystemExit('Mutation target missing or ambiguous: ' + old)
    return source.replace(old, new, 1)


# (label, mutate, (unit test, expected failures), (runtime assertion, sections passed))
MUTATIONS = [
    ('mode guard removed',
     lambda s: replace_once(s, GUARD, ''),
     rejects(ALL_MODES, 'not-rejected: create_primitive accepted outside Object Mode'),
     ('AssertionError: counterprobe: create_primitive accepted outside Object Mode', [])),
    ('guard moved after collection creation',
     lambda s: replace_once(replace_once(s, GUARD, ''), COLLECTION, COLLECTION + GUARD),
     rejects(ALL_MODES, 'side-effect: recorded before rejection: collections.new,scene.children.link'),
     ('AssertionError: counterprobe: compared state changed despite rejection', [])),
    ('only edit modes blocked',
     lambda s: replace_once(s, CONDITION, 'if bpy.context.mode.startswith("EDIT_"):'),
     rejects(NON_EDIT_MODES, 'not-rejected: create_primitive accepted outside Object Mode'),
     # Blender's own operator leaves Vertex Paint, which the suite checks first.
     ('AssertionError: PAINT_VERTEX: create_primitive changed the Blender mode',
      [SECTION_COUNTERPROBE, SECTION_EDIT_MODE])),
    ('mode switched automatically',
     lambda s: replace_once(s, RAISE, 'bpy.ops.object.mode_set(mode="OBJECT")'),
     rejects(ALL_MODES, 'mode-switched: create_primitive changed the Blender mode'),
     ('AssertionError: counterprobe: create_primitive changed the Blender mode', [])),
    ('guard rejects every mode',
     lambda s: replace_once(s, CONDITION, 'if True:'),
     (CREATES, [(None, None, 'AssertionError: object-mode-creation-rejected: '
                             'VALIDATION_ERROR: create_primitive requires Object Mode.')]),
     ('AssertionError: cube: object-mode-creation-rejected: '
      'VALIDATION_ERROR: create_primitive requires Object Mode.',
      [SECTION_COUNTERPROBE, SECTION_EDIT_MODE, SECTION_OTHER_MODES])),
]

# Negative controls: broken mutants that must never be accepted as any kill above.
# (label, mutate, levels, kind of failure the control has to actually produce)
DECOYS = [
    ('foreign assertion: wrong error status',
     lambda s: replace_once(s, RAISE, RAISE.replace('status=409', 'status=400')),
     ('unit', 'runtime'), 'foreign-assertion'),
    ('process ends with exit code 1 without any assertion',
     lambda s: replace_once(s, RAISE, 'import os; os._exit(1)'),
     ('unit', 'runtime'), 'silent-exit-1'),
    ('process aborts',
     lambda s: replace_once(s, RAISE, 'import os; os.abort()'),
     ('unit', 'runtime'), 'abort'),
    ('partial hole at SCULPT: subset of failures at unit level, real Blender crash at runtime',
     lambda s: replace_once(s, CONDITION, 'if bpy.context.mode not in ("OBJECT", "SCULPT"):'),
     ('unit', 'runtime'), 'sculpt-hole'),
]

UNIT_RUNNER = """import json, sys, unittest
sys.path.insert(0, 'tests/python')
r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(sys.argv[1]))
def entry(t, trace):
    params = getattr(t, 'params', {})
    return [getattr(t, 'test_case', t).id(), params.get('mode'), params.get('name_conflict'),
            trace.rstrip().splitlines()[-1]]
print('REPORT:' + json.dumps({'run': r.testsRun, 'failures': [entry(*f) for f in r.failures],
                              'errors': [entry(*e) for e in r.errors]}), flush=True)
sys.exit(2 if r.errors else 1 if r.failures else 0)
"""

EXCEPTION_LINE = re.compile(r'^[A-Za-z_][\w.]*(?:Error|Exception|Interrupt|Exit)(?::.*)?$')


def read_report(stdout):
    lines = [line for line in stdout.splitlines() if line.startswith('REPORT:')]
    return json.loads(lines[0][len('REPORT:'):]) if len(lines) == 1 else None


def judge_unit(returncode, stdout, expectation):
    """None if this is exactly the expected kill, otherwise why it is not."""
    test, expected = expectation
    if returncode != EXPECTED_EXIT:
        return f'exit code {returncode}, expected {EXPECTED_EXIT}'
    report = read_report(stdout)
    if report is None:
        return 'no test report: runner did not finish'
    if report['run'] != 1 or report['errors']:
        return f"run={report['run']}, errors={report['errors'][:2]}"
    test_id = 'test_primitive_mode.PrimitiveModeTests.' + test
    wanted = sorted(json.dumps([test_id, mode, conflict, message]) for mode, conflict, message in expected)
    actual = sorted(json.dumps(failure) for failure in report['failures'])
    if actual != wanted:
        unexpected = sorted(set(actual) - set(wanted))
        return (f'failure set differs: {len(actual)} observed, {len(wanted)} expected, '
                f'first unexpected: {unexpected[0] if unexpected else "none (some missing)"}')
    return None


def exception_lines(output):
    return [line.rstrip() for line in output.splitlines() if EXCEPTION_LINE.match(line.rstrip())]


def judge_runtime(returncode, output, expectation):
    """None if this is exactly the expected kill, otherwise why it is not."""
    assertion, sections = expectation
    if CRASH_MARKER in output:
        return f'Blender crashed ({CRASH_MARKER}, exit code {returncode})'
    if returncode != EXPECTED_EXIT:
        return f'exit code {returncode}, expected {EXPECTED_EXIT}'
    if RUNTIME_PASS in output:
        return 'regression reported success'
    if exception_lines(output) != [assertion]:
        return f'exception lines {exception_lines(output)[:3]}, expected exactly [{assertion!r}]'
    passed = [line.rstrip() for line in output.splitlines() if line.startswith('PASS: ')]
    if passed != sections:
        return f'sections passed before failure differ: {passed}'
    return None


def check_control_is_genuine(kind, level, code, output):
    """A control only proves something if it really failed in the advertised way."""
    if level == 'unit':
        report = read_report(output)
        genuine = {
            'foreign-assertion': lambda: code == 1 and report and report['failures'] and not report['errors'],
            'silent-exit-1': lambda: code == 1 and report is None,
            'abort': lambda: code not in (0, 1) and report is None,
            'sculpt-hole': lambda: code == 1 and report and len(report['failures']) == 2,
        }[kind]()
    else:
        found = exception_lines(output)
        genuine = {
            'foreign-assertion': lambda: code == 1 and len(found) == 1 and found[0].startswith('AssertionError: '),
            'silent-exit-1': lambda: code == 1 and not found and CRASH_MARKER not in output,
            'abort': lambda: code not in (0, 1) and not found,
            'sculpt-hole': lambda: code != 0 and CRASH_MARKER in output,
        }[kind]()
    if not genuine:
        raise SystemExit(f'Negative control "{kind}" did not fail as advertised at {level} level '
                         f'(exit {code}):\n{output[-3000:]}')


def main():
    with_blender = '--blender' in sys.argv[1:]
    blender = os.environ.get('BLENDER_BIN')
    if with_blender and not blender:
        raise SystemExit('--blender requires BLENDER_BIN')

    with tempfile.TemporaryDirectory(prefix='primitive-mode-mutations-') as temp:
        base = Path(temp)
        for folder in ('blender_addon', 'tests/python'):
            shutil.copytree(ROOT / folder, base / folder, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        target = base / REL
        original = target.read_text(encoding='utf-8')

        def unit(test=None):
            name = 'test_primitive_mode' + ('.PrimitiveModeTests.' + test if test else '')
            r = subprocess.run([sys.executable, '-B', '-c', UNIT_RUNNER, name],
                               cwd=base, capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout

        def runtime():
            r = subprocess.run(
                [blender, '--background', '--factory-startup', '--disable-autoexec',
                 '--gpu-backend', 'opengl', '--python-exit-code', str(EXPECTED_EXIT),
                 '--python', str(base / RUNTIME)],
                cwd=base, capture_output=True, text=True, errors='replace', timeout=240,
                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
            return r.returncode, r.stdout + r.stderr

        def baseline():
            code, out = unit()
            report = read_report(out)
            if code != 0 or not report or report['run'] != 2 or report['failures'] or report['errors']:
                raise SystemExit(f'Baseline failed or test count changed (exit {code}):\n{out}')
            if with_blender:
                code, out = runtime()
                if code != 0 or RUNTIME_PASS not in out or exception_lines(out):
                    raise SystemExit(f'Runtime baseline failed (exit {code}):\n{out}')

        baseline()
        for label, mutate, unit_expectation, runtime_expectation in MUTATIONS:
            target.write_text(mutate(original), encoding='utf-8')
            code, out = unit(unit_expectation[0])
            reason = judge_unit(code, out, unit_expectation)
            if reason:
                raise SystemExit(f'Mutation not proven (unit): {label}: {reason}')
            print(f'KILLED: {label} | unit: exit {code}, {len(unit_expectation[1])} exact failure(s)', flush=True)
            if with_blender:
                code, out = runtime()
                reason = judge_runtime(code, out, runtime_expectation)
                if reason:
                    raise SystemExit(f'Mutation not proven (runtime): {label}: {reason}\n{out[-3000:]}')
                print(f'        runtime: exit {code}, {runtime_expectation[0]}', flush=True)

        for label, mutate, levels, kind in DECOYS:
            target.write_text(mutate(original), encoding='utf-8')
            for level in levels:
                if level == 'runtime' and not with_blender:
                    continue
                if level == 'unit':
                    # Same narrowed run a real mutant gets.
                    code, out = unit(REJECTS)
                    verdicts = [judge_unit(code, out, m[2]) for m in MUTATIONS]
                else:
                    code, out = runtime()
                    verdicts = [judge_runtime(code, out, m[3]) for m in MUTATIONS]
                check_control_is_genuine(kind, level, code, out)
                if any(verdict is None for verdict in verdicts):
                    raise SystemExit(f'Oracle accepted a negative control: {label} ({level})')
                print(f'NOT COUNTED: {label} | {level}: exit {code}; rejected by all '
                      f'{len(verdicts)} expectations: {verdicts[0][:120]}', flush=True)

        target.write_text(original, encoding='utf-8')
        baseline()
    level = 'unit and Blender runtime' if with_blender else 'unit only (Blender runtime not run)'
    print(f'PASS: {len(MUTATIONS)} mutations killed on exact evidence, {len(DECOYS)} negative controls '
          f'not counted, baseline and restored baseline; {level}')


if __name__ == '__main__':
    main()
