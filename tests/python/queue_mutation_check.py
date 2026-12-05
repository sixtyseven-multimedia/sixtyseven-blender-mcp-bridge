"""Isolated command queue error recovery mutations."""

import io
import inspect
import sys
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "blender_addon"))
sys.path.insert(0, str(ROOT / "tests" / "python"))

import test_path_queue as tests
import blender_chatgpt_bridge.command_queue as engine

TARGET = "test_queue_recovers_from_unexpected_operation_error"

source = textwrap.dedent(
    inspect.getsource(engine.CommandQueue.execute_pending)
)

MUTATIONS = [
    (
        "leak_exception_message",
        '"Unexpected Blender operation failure."',
        'str(exc)',
        "SIMULATED_PRIVATE_RNA_DIAGNOSTIC",
    ),
    (
        "skip_job_finalization",
        "finally:\n            self._finish(job)",
        "finally:\n            pass",
        "Queue completion event was not signaled",
    ),
    (
        "stop_queue_after_error",
        'details={"type": type(exc).__name__}))',
        'details={"type": type(exc).__name__}))\n'
        '            return count + 1',
        "2 != 3",
    ),
]


def run():
    suite = unittest.TestSuite([
        tests.PathQueueTests(TARGET)
    ])

    result = unittest.TextTestRunner(
        stream=io.StringIO(),
        verbosity=0,
    ).run(suite)

    if result.testsRun != 1:
        raise AssertionError("Expected exactly one test")

    return result


for label, old, new, expected in MUTATIONS:
    if not run().wasSuccessful():
        raise AssertionError(f"{label}: baseline failed")

    if source.count(old) != 1:
        raise AssertionError(f"{label}: mutation anchor not unique")

    namespace = dict(vars(engine))

    exec(
        compile(
            source.replace(old, new, 1),
            f"<mutation:{label}>",
            "exec",
        ),
        namespace,
    )

    with patch.object(
        engine.CommandQueue,
        "execute_pending",
        namespace["execute_pending"],
    ):
        result = run()

    if result.errors or len(result.failures) != 1:
        raise AssertionError(
            f"{label}: mutation survived or caused runtime error"
        )

    traceback = result.failures[0][1]

    if (
        "AssertionError:" not in traceback
        or expected not in traceback
    ):
        raise AssertionError(
            f"{label}: unexpected failure\n{traceback}"
        )

    if not run().wasSuccessful():
        raise AssertionError(f"{label}: restored baseline failed")

    print(f"KILLED: {label}", flush=True)

print("PASS: 3/3 queue mutations and restored baselines")
