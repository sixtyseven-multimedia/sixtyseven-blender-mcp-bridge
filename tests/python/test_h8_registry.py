"""H8.0 registry witnesses independent of bpy."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))

from blender_chatgpt_bridge.command_queue import CommandQueue
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.transaction import Journal


class RegistryTests(unittest.TestCase):
    def submit(self, queue, operation_id, request_id, args=None, tool="test_write"):
        return queue.submit(request_id, tool, args or {}, True,
                            operation_id=operation_id, expected_session_id=queue.session_id)

    def test_capacity_conflicts_replay_and_legacy_ring(self):
        queue = CommandQueue()
        for index in range(500):
            job = self.submit(queue, str(index), f"operation-{index}")
            queue.execute_pending(lambda *_: {"index": index})
            self.assertTrue(job.event.is_set())
        with self.assertRaisesRegex(BridgeError, "register is full") as full:
            self.submit(queue, "500", "overflow")
        self.assertEqual(full.exception.details, {"reason": "operation_register_full"})
        known = self.submit(queue, "0", "duplicate")
        self.assertEqual(known.response["result"], {"index": 0})
        self.assertEqual(queue.depth, 0)
        for kwargs in ({"args": {"x": 1}}, {"tool": "other"}):
            with self.assertRaisesRegex(BridgeError, "already bound"):
                self.submit(queue, "0", "conflict", **kwargs)
        queue.submit("legacy", "get_status", {}, False)
        queue.execute_pending(lambda *_: {})
        self.assertEqual(queue.operation_status(request_id="operation-0")["state"], "unknown")
        self.assertEqual(queue.operation_status(operation_id="0")["state"], "succeeded")
        restarted = CommandQueue()
        with self.assertRaises(BridgeError) as caught:
            restarted.submit("stale", "test_write", {}, True,
                             operation_id="0", expected_session_id=queue.session_id)
        self.assertEqual(caught.exception.code, "OPERATION_CONFLICT")
        self.assertEqual(caught.exception.details, {"reason": "session_mismatch"})

    def test_replay_during_run_and_timeout(self):
        queue = CommandQueue()
        waiting = self.submit(queue, "queued", "one")
        self.assertEqual(queue.operation_status(operation_id="queued")["state"], "queued")
        self.assertEqual(queue.expire_wait(waiting), "not_started")
        self.assertEqual(queue.operation_status(operation_id="queued")["state"], "not_started")
        queue.execute_pending(lambda *_: self.fail("Canceled command executed"))
        running = self.submit(queue, "running", "two")

        def dispatch(*_args):
            self.assertEqual(queue.operation_status(operation_id="running")["state"], "running")
            self.assertIs(self.submit(queue, "running", "three"), running)
            self.assertEqual(queue.expire_wait(running), "running")
            return {"image_base64": "pixels", "metadata": "x" * 70_000}

        queue.execute_pending(dispatch)
        self.assertEqual(queue.expire_wait(running), None)
        status = queue.operation_status(operation_id="running")
        self.assertEqual((status["state"], status["recovery"]), ("succeeded", "not_needed"))
        self.assertTrue(status["result_omitted"])

    def test_recovery_outcomes_and_write_block(self):
        queue = CommandQueue()
        for code, state, recovery in (
            ("VALIDATION_ERROR", "failed", "rolled_back"),
            ("OPERATION_ABORTED", "aborted", "rolled_back"),
            ("ROLLBACK_INCOMPLETE", "failed", "rollback_incomplete"),
        ):
            self.submit(queue, code, code)

            def dispatch(*_args):
                raise BridgeError(code, "Synthetic failure.", details={"recovery": "rolled_back"})

            queue.execute_pending(dispatch)
            status = queue.operation_status(operation_id=code)
            self.assertEqual((status["state"], status["recovery"]), (state, recovery))
        with self.assertRaises(BridgeError):
            self.submit(queue, "blocked", "blocked")
        queue.submit("read", "get_status", {}, False)
        queue.execute_pending(lambda *_: {"image_base64": "omit", "size": 1})
        self.assertEqual(queue.operation_status(request_id="read")["result"], {"size": 1})
        queue = CommandQueue()
        self.submit(queue, "committed", "committed")

        def cleanup_failure(*_args):
            with Journal() as journal:
                journal.cleanup_after_commit("private mesh", lambda: self.fail("Synthetic cleanup failure"))
                journal.commit()

        queue.execute_pending(cleanup_failure)
        status = queue.operation_status(operation_id="committed")
        self.assertEqual((status["state"], status["recovery"]), ("succeeded", "committed_cleanup_failed"))
        self.assertEqual(status["leftover_names"], ["private mesh"])
