import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))

from blender_chatgpt_bridge.graph_codec import graph_revision
from blender_chatgpt_bridge.graph_engine import GraphEdit, run_graph_patch
from blender_chatgpt_bridge.protocol import BridgeError


class FakeGraph:
    def __init__(self):
        self.state = {"nodes": [], "links": []}
        self.fail_at = None
        self.fail_undo = False
        self.prepared = False

    def snapshot(self):
        return copy.deepcopy(self.state)

    def prepare(self, operations):
        self.prepared = True
        names = {node["name"] for node in self.state["nodes"]}
        planned = []
        for index, operation in enumerate(operations):
            name = operation["name"]
            if name in names:
                continue
            names.add(name)
            node = {"name": name, "type": "ShaderNodeValue"}

            def apply(edit_index=index, new_node=node):
                self.state["nodes"].append(new_node)
                if self.fail_at == edit_index:
                    raise RuntimeError("Injected failure after append")

            def undo(new_node=node):
                if self.fail_undo:
                    raise RuntimeError("Injected undo failure")
                self.state["nodes"].remove(new_node)

            planned.append(GraphEdit(apply, undo))
        return planned


class GraphJournalTests(unittest.TestCase):
    operations = [{"name": "First"}, {"name": "Second"}, {"name": "Third"}]

    def test_revision_conflict_prevents_preparation(self):
        graph = FakeGraph()
        with self.assertRaises(BridgeError) as caught:
            run_graph_patch(graph, self.operations, expected_revision="g2:stale")
        self.assertEqual(caught.exception.code, "REVISION_CONFLICT")
        self.assertFalse(graph.prepared)
        self.assertEqual(graph.state["nodes"], [])

    def test_every_partial_edit_is_reversed(self):
        for index in range(len(self.operations)):
            graph = FakeGraph()
            graph.fail_at = index
            before = graph_revision(graph.snapshot())
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, "after append"):
                run_graph_patch(graph, self.operations, expected_revision=before)
            self.assertEqual(graph.state["nodes"], [])
            self.assertEqual(graph_revision(graph.snapshot()), before)

    def test_abort_after_last_edit_rolls_back(self):
        graph = FakeGraph()
        before = graph_revision(graph.snapshot())

        def checkpoint():
            if len(graph.state["nodes"]) == len(self.operations):
                raise BridgeError("OPERATION_ABORTED", "Test cancellation.", status=409)

        with self.assertRaises(BridgeError) as caught:
            run_graph_patch(graph, self.operations, expected_revision=before, checkpoint=checkpoint)
        self.assertEqual(caught.exception.code, "OPERATION_ABORTED")
        self.assertEqual(graph_revision(graph.snapshot()), before)

    def test_rollback_error_exposes_both_revisions(self):
        graph = FakeGraph()
        graph.fail_at = 0
        graph.fail_undo = True
        before = graph_revision(graph.snapshot())
        with self.assertRaises(BridgeError) as caught:
            run_graph_patch(graph, self.operations, expected_revision=before)
        self.assertEqual(caught.exception.code, "ROLLBACK_INCOMPLETE")
        self.assertEqual(caught.exception.details["inspect"], {
            "revision_before": before,
            "current_revision": graph_revision(graph.snapshot()),
            "failed_undo_steps": [0],
        })

    def test_noop_preserves_revision_for_an_already_applied_patch(self):
        graph = FakeGraph()
        first = run_graph_patch(graph, self.operations, expected_revision=graph_revision(graph.snapshot()))
        second = run_graph_patch(graph, self.operations, expected_revision=first["revision_after"])
        self.assertTrue(first["changed"])
        self.assertFalse(second["changed"])
        self.assertEqual(first["revision_after"], second["revision_after"])
        self.assertEqual(len(graph.state["nodes"]), len(self.operations))
