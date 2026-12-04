"""Python side of the MCP schema contract: the same frozen vectors, the same expected verdicts.

Every difference from the expected (TypeScript) verdict must be listed in
contract/python-deviations.json, and every listed difference must still occur.
Read-only: nothing here changes reference data.
"""
import hashlib
import json
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / 'contract'
sys.path.insert(0, str(ROOT / 'blender_addon'))
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.validation import OPERATION_NAMES, validate_operation_args, validate_request_envelope


def load(name):
    return json.loads((CONTRACT / name).read_text(encoding='utf-8'))


def expand(value):
    """Mirror of expand() in tests/contract/data.ts; both check expander-selftest.json."""
    if isinstance(value, list):
        return [expand(v) for v in value]
    if not isinstance(value, dict):
        return value
    key = next(iter(value)) if len(value) == 1 else ''
    if not key.startswith('$'):
        return {k: expand(v) for k, v in value.items()}
    arg = value[key]
    if key == '$chars':
        return arg[0] * arg[1]
    if key == '$cat':
        return ''.join(expand(part) for part in arg)
    if key == '$repeat':
        return [expand(arg[0]) for _ in range(arg[1])]
    if key == '$range':
        return list(range(arg))
    if key == '$names':
        return [f'n{i}' for i in range(arg)]
    if key == '$pairs':
        out, b = [], 1
        while len(out) < arg:
            out.extend([a, b] for a in range(b))
            b += 1
        return out[:arg]
    if key == '$triples':
        out, c = [], 2
        while len(out) < arg:
            out.extend([a, b, c] for b in range(1, c) for a in range(b))
            c += 1
        return out[:arg]
    if key == '$faces':
        return [[i + k for k in range(arg[1])] for i in range(arg[0])]
    if key == '$points':
        return [{'co': [i, 0, 0]} for i in range(arg)]
    if key == '$line3':
        return [[i, 0, 0] for i in range(arg)]
    if key == '$line2':
        return [[i, 0] for i in range(arg)]
    raise ValueError(f'Unknown directive {key}')


def vectors():
    for path in sorted((CONTRACT / 'vectors').glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        for vector in data['vectors']:
            yield data['tool'], {**vector, 'args': expand(vector['args']),
                                 **({'wire': expand(vector['wire'])} if 'wire' in vector else {})}


def verdict(operation, args):
    """accept | reject (clean BridgeError) | crash (any other exception)."""
    try:
        validate_request_envelope({'request_id': str(uuid.uuid4()), 'operation': operation, 'args': json.loads(json.dumps(args))})
        return 'accept'
    except BridgeError:
        return 'reject'
    except Exception:
        return 'crash'


# Some mutation scripts run test discovery inside a partial copy that holds only blender_addon/ and
# tests/python/. Skip there and only there: in a full checkout (package.json present) a missing
# contract/ directory must fail loudly.
PARTIAL_COPY = not CONTRACT.exists() and not (ROOT / 'package.json').exists()


@unittest.skipIf(PARTIAL_COPY, 'partial copy without contract data')
class ContractVectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = list(vectors())
        register = load('python-deviations.json')
        cls.catalogue = {d['id']: d for d in register['catalogue']}
        cls.entries = register['entries']

    def test_expander_matches_shared_expectations(self):
        for case in load('expander-selftest.json')['cases']:
            self.assertEqual(expand(case['input']), case['expected'])

    def test_reference_files_are_frozen(self):
        manifest = load('manifest.json')['files']
        actual = {p.relative_to(CONTRACT).as_posix():
                  hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
                  for p in sorted(CONTRACT.rglob('*.json')) if p.name != 'manifest.json'}
        self.assertEqual(actual, manifest)

    def test_vector_set_is_complete(self):
        counts = {}
        for tool, _ in self.all:
            counts[tool] = counts.get(tool, 0) + 1
        self.assertEqual(counts, load('manifest.json')['vectorCounts'])
        self.assertEqual(set(counts), OPERATION_NAMES)

    def test_register_is_well_formed(self):
        ids = {v['id']: v for _, v in self.all}
        seen = set()
        for entry in self.entries:
            self.assertIn(entry['vector'], ids)
            self.assertNotIn(entry['vector'], seen)
            seen.add(entry['vector'])
            self.assertIn(entry['deviation'], self.catalogue)
            self.assertEqual(entry['observed'], self.catalogue[entry['deviation']]['observed'])
            self.assertNotEqual(entry['observed'], ids[entry['vector']]['expect'])
        self.assertEqual({e['deviation'] for e in self.entries}, set(self.catalogue), 'unused catalogue entry')
        for item in self.catalogue.values():
            self.assertTrue(item['source'] and item['text'])

    def test_verdicts_match_except_registered_deviations(self):
        listed = {e['vector']: e['observed'] for e in self.entries}
        actual = {}
        for tool, vector in self.all:
            result = verdict(tool, vector['args'])
            if result != vector['expect']:
                actual[vector['id']] = result
        self.assertEqual(sorted(set(actual) - set(listed)), [], 'unregistered deviation')
        self.assertEqual(sorted(set(listed) - set(actual)), [], 'stale register entry')
        self.assertEqual(actual, listed, 'deviation changed its behaviour')

    def test_bridge_accepts_what_the_server_sends(self):
        """C15 counterpart: every hand-written wire expectation passes both Python validation passes."""
        checked = 0
        for tool, vector in self.all:
            if 'wire' not in vector:
                continue
            with self.subTest(vector=vector['id']):
                first = validate_request_envelope({'request_id': str(uuid.uuid4()), 'operation': tool, 'args': vector['wire']})[2]
                self.assertEqual(validate_operation_args(tool, first), first)
            checked += 1
        self.assertGreater(checked, 50)

    def test_variants_match_inventory(self):
        """C10 on the Python side: every inventoried variant is accepted, an unknown one is rejected."""
        inventory = load('inventory.json')['tools']
        for tool, shape in inventory.items():
            if not shape['tag']:
                continue
            positives = {v['variant']: v for t, v in self.all if t == tool and v['kind'] == 'positive' and v['id'].endswith('.min')}
            self.assertEqual(set(positives), set(shape['variants']), tool)
            for name, vector in positives.items():
                with self.subTest(tool=tool, variant=name):
                    self.assertEqual(verdict(tool, vector['args']), 'accept')
                    self.assertEqual(verdict(tool, {**vector['args'], shape['tag']: 'zz'}), 'reject')


if __name__ == '__main__':
    unittest.main()
