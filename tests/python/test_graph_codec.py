import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))

from blender_chatgpt_bridge.graph_codec import MAX_NODES, graph_revision
from blender_chatgpt_bridge.protocol import BridgeError


class GraphRevisionTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            "tree_type": "ShaderNodeTree", "tree_name": "Test",
            "nodes": [
                {"name": "B", "type": "ShaderNodeGroup", "group": {"name": "G", "revision": "g2:abc"}},
                {"name": "A", "type": "ShaderNodeValue", "location": [1.124, -0.001],
                 "inputs": {"Value": 0.2}, "props": {"z": 2, "a": 1}},
            ],
            "links": [
                {"from_node": "A", "from_socket": "Value", "to_node": "B", "to_socket": "Float", "mute": False},
                {"from_node": "A", "from_socket": "Value", "to_node": "B", "to_socket": "Other", "mute": True},
            ],
        }

    def test_collection_order_does_not_change_revision(self):
        changed = copy.deepcopy(self.state)
        changed["nodes"].reverse()
        changed["links"].reverse()
        changed["nodes"][0]["props"] = {"a": 1, "z": 2}
        changed["nodes"][0]["location"] = [1.121, 0.001]
        self.assertRegex(graph_revision(self.state), r"^g2:[0-9a-f]{64}$")
        self.assertEqual(graph_revision(self.state), graph_revision(changed))

    def test_semantic_changes_invalidate_revision(self):
        changes = (
            lambda graph: graph["links"][0].update(mute=True),
            lambda graph: graph["nodes"][0]["group"].update(revision="g2:other"),
            lambda graph: graph["nodes"][1]["inputs"].update(Value=0.8),
            lambda graph: graph["nodes"][1].update(location=[1.135, 0]),
        )
        for alter in changes:
            changed = copy.deepcopy(self.state)
            alter(changed)
            self.assertNotEqual(graph_revision(self.state), graph_revision(changed))

    def test_invalid_or_unbounded_state_is_rejected(self):
        for nodes, code in (
            ([{"name": "many"}] * (MAX_NODES + 1), "GRAPH_LIMIT_EXCEEDED"),
            ([{"name": "bad", "inputs": {"Value": float("inf")}}], "VALIDATION_ERROR"),
            ([{"name": "bad", "location": [0, float("nan")]}], "VALIDATION_ERROR"),
        ):
            with self.subTest(code=code), self.assertRaises(BridgeError) as caught:
                graph_revision({**self.state, "nodes": nodes})
            self.assertEqual(caught.exception.code, code)
