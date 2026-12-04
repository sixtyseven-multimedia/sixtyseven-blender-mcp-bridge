"""The kill verdict of primitive_mode_mutation_check must not accept look-alikes.

Synthetic process results, no Blender needed, so this runs in CI. The same property
is demonstrated with real processes by the mutation check's negative controls.
"""
import json
import unittest

import primitive_mode_mutation_check as oracle

TEST_ID = 'test_primitive_mode.PrimitiveModeTests.'
ASSERTION = 'AssertionError: counterprobe: create_primitive accepted outside Object Mode'
SECTION = oracle.SECTION_COUNTERPROBE
RUNTIME_EXPECTATION = (ASSERTION, [SECTION])
RUNTIME_OUTPUT = f'{SECTION}\nTraceback (most recent call last):\n  File "x.py", line 1\n{ASSERTION}\n'
UNIT_EXPECTATION = oracle.rejects(('EDIT_MESH', 'SCULPT'), 'expected')


def report(failures, errors=(), run=1):
    return 'REPORT:' + json.dumps({'run': run, 'failures': failures, 'errors': list(errors)}) + '\n'


def expected_failures():
    test, rows = UNIT_EXPECTATION
    return [[TEST_ID + test, mode, conflict, message] for mode, conflict, message in rows]


class UnitVerdictTests(unittest.TestCase):
    def judge(self, code, out):
        return oracle.judge_unit(code, out, UNIT_EXPECTATION)

    def test_exact_evidence_is_a_kill_in_any_order(self):
        self.assertIsNone(self.judge(1, report(expected_failures())))
        self.assertIsNone(self.judge(1, report(expected_failures()[::-1])))

    def test_only_the_expected_exit_code_counts(self):
        for code in (0, 2, 3, 11, 139, -6, -11, 3221225477):
            with self.subTest(code=code):
                self.assertIsNotNone(self.judge(code, report(expected_failures())))

    def test_look_alikes_are_not_kills(self):
        good = expected_failures()
        foreign = [row[:3] + ['AssertionError: something else'] for row in good]
        extended = [row[:3] + [row[3] + ' and more'] for row in good]
        other_test = [[TEST_ID + oracle.CREATES] + row[1:] for row in good]
        cases = {
            'foreign assertion': report(foreign),
            'message only starts with the expected text': report(extended),
            'one foreign failure among expected ones': report(good[:-1] + foreign[-1:]),
            'additional failure': report(good + foreign[:1]),
            'missing failure': report(good[:-1]),
            'duplicate instead of missing failure': report(good[:-1] + good[:1]),
            'other test': report(other_test),
            'error next to expected failures': report(good, errors=foreign[:1]),
            'wrong number of tests': report(good, run=2),
            'no report (crash or hard exit)': '',
            'two reports': report(good) + report(good),
        }
        for label, out in cases.items():
            with self.subTest(label):
                self.assertIsNotNone(self.judge(1, out))


class RuntimeVerdictTests(unittest.TestCase):
    def judge(self, code, out):
        return oracle.judge_runtime(code, out, RUNTIME_EXPECTATION)

    def test_exact_evidence_is_a_kill(self):
        self.assertIsNone(self.judge(1, RUNTIME_OUTPUT))

    def test_only_the_expected_exit_code_counts(self):
        for code in (0, 2, 3, 11, 139, -6, -11, 3221225477):
            with self.subTest(code=code):
                self.assertIsNotNone(self.judge(code, RUNTIME_OUTPUT))

    def test_crash_never_counts_even_with_expected_text_and_exit_code(self):
        verdict = self.judge(1, RUNTIME_OUTPUT + 'Error   : ' + oracle.CRASH_MARKER + '\n')
        self.assertIsNotNone(verdict, 'a crash was counted as a kill')
        self.assertIn('crashed', verdict)

    def test_look_alikes_are_not_kills(self):
        cases = {
            'foreign assertion': RUNTIME_OUTPUT.replace(ASSERTION, 'AssertionError: other'),
            'message only starts with the expected text': RUNTIME_OUTPUT.replace(ASSERTION, ASSERTION + ' (x)'),
            'text only in a quoted source line': f'{SECTION}\n    raise X("{ASSERTION}")\n',
            'other exception type': RUNTIME_OUTPUT.replace('AssertionError: ', 'RuntimeError: '),
            'second exception': RUNTIME_OUTPUT + 'ValueError: later\n',
            'no exception at all': SECTION + '\n',
            'section missing': RUNTIME_OUTPUT.replace(SECTION + '\n', ''),
            'additional section': oracle.SECTION_EDIT_MODE + '\n' + RUNTIME_OUTPUT,
            'suite reported success': RUNTIME_OUTPUT + oracle.RUNTIME_PASS + '\n',
        }
        for label, out in cases.items():
            with self.subTest(label):
                self.assertIsNotNone(self.judge(1, out))


if __name__ == '__main__':
    unittest.main()
