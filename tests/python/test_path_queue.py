from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.command_queue import CommandQueue
from blender_chatgpt_bridge.path_sandbox import SafePathResolver
from blender_chatgpt_bridge.protocol import BridgeError


class PathQueueTests(unittest.TestCase):
    def test_path_sandbox_rejects_escape_and_existing_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resolver = SafePathResolver(root)
            target = resolver.resolve_new_file("nested/file.blend", create_directories=True)
            self.assertTrue(str(target).startswith(str(root.resolve())))
            target.write_text("exists", encoding="utf-8")
            with self.assertRaises(BridgeError) as ctx:
                resolver.resolve_new_file("nested/file.blend")
            self.assertEqual(ctx.exception.code, "TARGET_ALREADY_EXISTS")
            with self.assertRaises(BridgeError):
                resolver.resolve_new_file("../escape.blend")

    def test_queue_full_and_deduplication(self) -> None:
        queue = CommandQueue(max_size=1)
        first = queue.submit("req-1", "get_status", {}, False)
        duplicate = queue.submit("req-1", "get_status", {}, False)
        self.assertIs(first, duplicate)
        with self.assertRaises(BridgeError) as ctx:
            queue.submit("req-2", "get_status", {}, False)
        self.assertEqual(ctx.exception.code, "QUEUE_FULL")

    def test_invalid_result_does_not_stop_later_scene_summary(self) -> None:
        queue = CommandQueue()
        invalid = queue.submit("faces", "get_mesh", {}, False)
        summary = queue.submit("summary", "get_scene_summary", {}, False)

        def dispatch(operation, _args):
            return {"smooth": object()} if operation == "get_mesh" else {"objects": []}

        self.assertEqual(queue.execute_pending(dispatch), 2)
        self.assertTrue(invalid.event.is_set())
        self.assertEqual(invalid.response["error"]["code"], "INTERNAL_ERROR")
        self.assertTrue(summary.event.is_set())
        self.assertEqual(summary.response["result"], {"objects": []})

    def test_queue_recovers_from_unexpected_operation_error(self) -> None:
        queue = CommandQueue(max_size=3)

        before = queue.submit(
            "req-before", "get_status", {}, False
        )
        failing = queue.submit(
            "req-failing", "get_shader_capabilities", {}, False
        )
        after = queue.submit(
            "req-after", "get_status", {}, False
        )

        calls = []
        secret = "SIMULATED_PRIVATE_RNA_DIAGNOSTIC"

        def dispatcher(operation, args):
            calls.append(operation)

            if operation == "get_shader_capabilities":
                raise ReferenceError(secret)

            return {"available": True}

        self.assertEqual(queue.depth, 3)

        executed = queue.execute_pending(dispatcher)

        self.assertEqual(executed, 3)
        self.assertEqual(queue.depth, 0)

        self.assertEqual(calls, [
            "get_status",
            "get_shader_capabilities",
            "get_status",
        ])

        for job in (before, failing, after):
            self.assertTrue(job.started)
            self.assertTrue(job.event.is_set(), "Queue completion event was not signaled")
            self.assertIsNotNone(job.response)
            self.assertEqual(
                job.response["request_id"], job.request_id
            )

        for job in (before, after):
            self.assertTrue(job.response["ok"])
            self.assertEqual(
                job.response["result"], {"available": True}
            )

        self.assertFalse(failing.response["ok"])
        self.assertNotIn("result", failing.response)

        self.assertEqual(failing.response["error"], {
            "code": "INTERNAL_ERROR",
            "message": "Unexpected Blender operation failure.",
            "details": {"type": "ReferenceError"},
        })

        self.assertNotIn(secret, repr(failing.response))

        replay = queue.submit(
            "req-failing", "get_shader_capabilities", {}, False
        )

        self.assertIsNot(replay, failing)
        self.assertTrue(replay.event.is_set())
        self.assertEqual(replay.response, failing.response)
        self.assertEqual(queue.depth, 0)
        self.assertEqual(queue.execute_pending(dispatcher), 0)
        self.assertEqual(len(calls), 3)

        fresh = queue.submit(
            "req-fresh", "get_status", {}, False
        )

        self.assertEqual(queue.execute_pending(dispatcher), 1)
        self.assertTrue(fresh.event.is_set())
        self.assertTrue(fresh.response["ok"])
        self.assertEqual(len(calls), 4)
        self.assertEqual(queue.depth, 0)

    def test_queue_timeout_cancellation_prevents_execution(self) -> None:
        queue = CommandQueue(max_size=1)
        job = queue.submit("req-1", "create_primitive", {}, True)
        self.assertEqual(queue.expire_wait(job), "not_started")
        calls: list[str] = []
        queue.execute_pending(lambda operation, _args: calls.append(operation))
        self.assertEqual(calls, [])
        self.assertTrue(job.event.is_set())
        self.assertFalse(job.response["ok"])
        self.assertEqual(job.response["error"]["details"], {"execution_state": "not_started"})

    def test_queue_timeout_after_claim_or_completion_preserves_result(self) -> None:
        queue = CommandQueue()
        job = queue.submit("req-1", "create_primitive", {}, True)

        def dispatch(_operation, _args):
            self.assertEqual(queue.expire_wait(job), "running")
            return {"name": "Result"}

        self.assertEqual(queue.execute_pending(dispatch), 1)
        self.assertIsNone(queue.expire_wait(job))
        self.assertEqual(job.response["result"], {"name": "Result"})


if __name__ == "__main__":
    unittest.main()
