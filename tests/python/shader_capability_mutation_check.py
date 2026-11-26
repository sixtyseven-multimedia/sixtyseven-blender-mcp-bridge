"""Targeted shader capability mutation checks."""

import io
import sys
import unittest
import inspect
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(root / "blender_addon"))
sys.path.insert(0, str(root / "tests" / "python"))

import test_shader_capabilities as tests
import blender_chatgpt_bridge.shader_capabilities as engine

source = inspect.getsource(engine.inspect_socket)

mutations = [
    (
        "allow_unknown_rna_readonly",
        'elif instance_readonly is False and declared_readonly is False:',
        'elif instance_readonly is False:',
        "test_unknown_rna_readonly",
        None,
    ),
    (
        "allow_missing_rna_readonly",
        'elif instance_readonly is False and declared_readonly is False:',
        'elif instance_readonly is False:',
        "test_missing_rna_readonly",
        None,
    ),
    (
        "ignore_link",
        'elif linked is not False:',
        'elif False:',
        "test_state_counterprobes",
        "SOCKET_LINKED_OR_UNKNOWN",
    ),
    (
        "ignore_availability",
        'elif enabled is not True or unavailable is not False:',
        'elif False:',
        "test_state_counterprobes",
        "SOCKET_UNAVAILABLE",
    ),
    (
        "ignore_material_readonly",
        'elif getattr(material, "is_editable", None) is not True:',
        'elif False:',
        "test_state_counterprobes",
        "MATERIAL_NOT_EDITABLE",
    ),
    (
        "ignore_tree_readonly",
        'elif getattr(material.node_tree, "is_editable", None) is not True:',
        'elif False:',
        "test_state_counterprobes",
        "NODE_TREE_NOT_EDITABLE",
    ),
    (
        "ignore_rna_readonly",
        'elif readonly is not False:',
        'elif False:',
        "test_state_counterprobes",
        "RNA_READONLY_OR_UNKNOWN",
    ),
    (
        "ignore_duplicate_identifier",
        'if not identifier or counts[identifier] != 1:',
        'if not identifier:',
        "test_duplicate_identifier",
        None,
    ),
    (
        "ignore_support_policy",
        'elif not supported:',
        'elif False:',
        "test_state_counterprobes",
        "UNSUPPORTED_CAPABILITY",
    ),
    (
        "ignore_unreadable_value",
        'elif not readable:',
        'elif False:',
        "test_state_counterprobes",
        "VALUE_NOT_READABLE",
    ),
    (
        "always_deny",
        '"write_eligible": reason is None,',
        '"write_eligible": False,',
        "test_positive_control",
        None,
    ),
]


def run_test(name):
    suite = unittest.TestSuite([
        tests.ShaderCapabilitiesTests(name)
    ])

    return unittest.TextTestRunner(
        stream=io.StringIO(),
        verbosity=0
    ).run(suite)


for name, old, new, test_name, reason in mutations:
    baseline = run_test(test_name)

    if not baseline.wasSuccessful():
        raise AssertionError(
            f"{name}: baseline test failed"
        )

    if source.count(old) != 1:
        raise AssertionError(
            f"{name}: mutation target not unique"
        )

    namespace = dict(vars(engine))
    exec(
        compile(
            source.replace(old, new, 1),
            f"<mutation:{name}>",
            "exec"
        ),
        namespace
    )

    mutated = namespace["inspect_socket"]

    with patch.object(engine, "inspect_socket", mutated):
        with patch.object(tests, "inspect_socket", mutated):
            result = run_test(test_name)

    if result.errors:
        raise AssertionError(
            f"{name}: unexpected runtime error"
        )

    if not result.failures:
        raise AssertionError(
            f"{name}: mutation survived"
        )

    for test, traceback in result.failures:
        if "AssertionError:" not in traceback:
            raise AssertionError(
                f"{name}: unrelated failure"
            )

        if reason and reason not in str(test):
            raise AssertionError(
                f"{name}: wrong counterprobe failed"
            )

        expected = (
            "False is not true"
            if name == "always_deny"
            else "True is not false"
        )

        if expected not in traceback:
            raise AssertionError(
                f"{name}: wrong assertion failed"
            )

    restored = run_test(test_name)

    if not restored.wasSuccessful():
        raise AssertionError(
            f"{name}: restored baseline failed"
        )

    print(f"PASS: {name}")

print(
    f"PASS: {len(mutations)}/{len(mutations)} "
    "targeted mutations detected"
)

# Verify material addressing against the original ambiguous lookup.
from blender_chatgpt_bridge.operations import material_inspection

test_name = "test_material_addressing"

if not run_test(test_name).wasSuccessful():
    raise AssertionError("Material baseline failed")


def ambiguous_material(name):
    material = material_inspection._bpy().data.materials.get(name)

    if material is None:
        raise material_inspection.BridgeError(
            "MATERIAL_NOT_FOUND",
            f"Material not found: {name}",
            status=409,
        )

    return material


with patch.object(
    material_inspection, "_material", ambiguous_material
):
    result = run_test(test_name)

if result.errors:
    raise AssertionError("Unexpected runtime error")
if len(result.failures) != 1:
    raise AssertionError("Material mutation not detected")

if "BridgeError not raised" not in result.failures[0][1]:
    raise AssertionError("Wrong assertion failed")

if not run_test(test_name).wasSuccessful():
    raise AssertionError("Restored baseline failed")

print("PASS: allow_ambiguous_material_name")
policy_source = inspect.getsource(engine.bridge_support)

policy_mutations = [
    (
        "allow_unknown_input",
        "return node_type in SUPPORTED_INPUT_TYPES",
        "return True",
        "test_input_policy",
        "True is not False",
    ),
    (
        "deny_supported_input",
        "return node_type in SUPPORTED_INPUT_TYPES",
        "return False",
        "test_input_policy",
        "False is not True",
    ),
    (
        "ignore_output_identifier",
        "return (node_type, identifier) in SUPPORTED_OUTPUTS",
        "return any(t == node_type for t, _ in SUPPORTED_OUTPUTS)",
        "test_output_policy",
        "True is not False",
    ),
    (
        "allow_unsupported_value",
        "if kind not in VALUE_TYPES:",
        "if False:",
        "test_output_policy",
        "True is not False",
    ),
]

for label, old, new, target, expected in policy_mutations:
    if not run_test(target).wasSuccessful():
        raise AssertionError(f"{label}: baseline failed")

    if policy_source.count(old) != 1:
        raise AssertionError(f"{label}: mutation anchor not unique")

    namespace = dict(vars(engine))

    exec(
        compile(
            policy_source.replace(old, new, 1),
            f"<mutation:{label}>",
            "exec",
        ),
        namespace,
    )

    with patch.object(
        engine, "bridge_support", namespace["bridge_support"]
    ):
        result = run_test(target)

    if result.errors or not result.failures:
        raise AssertionError(
            f"{label}: mutation survived or caused runtime error"
        )

    for _, traceback in result.failures:
        if expected not in traceback:
            raise AssertionError(
                f"{label}: unexpected assertion failure"
            )

    if not run_test(target).wasSuccessful():
        raise AssertionError(f"{label}: restored baseline failed")

    print(f"PASS: {label}")

# Restore the original unsafe RNA type access in isolation.
target = "test_missing_rna_type"
source = inspect.getsource(engine.value_type)

old = 'rna = getattr(prop, "type", None)'
new = 'rna = prop.type'

if not run_test(target).wasSuccessful():
    raise AssertionError("RNA type baseline failed")

if source.count(old) != 1:
    raise AssertionError("RNA type mutation anchor not unique")

namespace = dict(vars(engine))

exec(
    compile(
        source.replace(old, new, 1),
        "<mutation:unsafe_rna_type>",
        "exec",
    ),
    namespace,
)

with patch.object(engine, "value_type", namespace["value_type"]):
    result = run_test(target)

if (
    result.testsRun != 1
    or result.failures
    or len(result.errors) != 1
):
    raise AssertionError("Unexpected RNA mutation result")

traceback = result.errors[0][1]

if (
    "AttributeError:" not in traceback
    or "has no attribute 'type'" not in traceback
    or 'File "<mutation:unsafe_rna_type>"' not in traceback
    or "in value_type" not in traceback
    or "in test_missing_rna_type" not in traceback
):
    print(traceback, flush=True)
    raise AssertionError("Unexpected RNA mutation error")

if not run_test(target).wasSuccessful():
    raise AssertionError("Restored RNA baseline failed")

print("PASS: unsafe_rna_type")
# Restore the original Unicode codepoint limit in isolation.
target = "test_unicode_value_limits"
source = inspect.getsource(engine.read_value)

old = "+ sum(ord(char) > 0xFFFF for char in value)"
new = "+ 0"

if not run_test(target).wasSuccessful():
    raise AssertionError("Unicode baseline failed")

if source.count(old) != 1:
    raise AssertionError("Unicode mutation anchor not unique")

namespace = dict(vars(engine))

exec(
    compile(
        source.replace(old, new, 1),
        "<mutation:unicode_codepoint_limit>",
        "exec",
    ),
    namespace,
)

with patch.object(engine, "read_value", namespace["read_value"]):
    with patch.object(tests, "read_value", namespace["read_value"]):
        result = run_test(target)

if (
    result.testsRun != 1
    or result.errors
    or len(result.failures) != 4
):
    raise AssertionError("Unexpected Unicode mutation result")

for test, traceback in result.failures:
    if (
        "expected=False" not in str(test)
        or "True" not in traceback
        or "(False, None)" not in traceback
        or "AssertionError:" not in traceback
    ):
        raise AssertionError("Unexpected Unicode assertion")

if not run_test(target).wasSuccessful():
    raise AssertionError("Restored Unicode baseline failed")

print("PASS: unicode_codepoint_limit")
print("PASS: 18/18 total targeted mutation checks")
