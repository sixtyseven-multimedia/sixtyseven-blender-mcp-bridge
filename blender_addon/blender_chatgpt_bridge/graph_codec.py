"""Canonical JSON state and versioned revisions for ShaderNodeTree graphs."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

from .protocol import BridgeError

MAX_NODES = 256
MAX_LINKS = 1024
MAX_GROUP_DEPTH = 8
MAX_STATE_BYTES = 4 * 1024 * 1024


def _location(value: Any) -> list[float]:
    if len(value) != 2 or any(type(axis) not in (int, float) or not math.isfinite(axis) for axis in value):
        raise BridgeError("VALIDATION_ERROR", "Malformed node location.", status=409)
    return [round(float(axis), 2) or 0.0 for axis in value]


def canonical_graph(state: Mapping[str, Any]) -> bytes:
    """Encode an adapter snapshot; group references carry revisions, never RNA objects.

    The adapter projects allowed node values and material/image metadata before
    serialization. Ordered data inside a node, such as a ramp, retains its order.
    """
    nodes = state["nodes"]
    links = state["links"]
    if len(nodes) > MAX_NODES or len(links) > MAX_LINKS:
        raise BridgeError("GRAPH_LIMIT_EXCEEDED", "Graph exceeds the node or link limit.", status=409)
    projection = dict(state)
    projection["nodes"] = []
    for node in sorted(nodes, key=lambda item: item["name"]):
        normalized = dict(node)
        if "location" in normalized:
            normalized["location"] = _location(normalized["location"])
        projection["nodes"].append(normalized)
    projection["links"] = sorted(links, key=lambda item: (
        item["from_node"], item["from_socket"], item["to_node"], item["to_socket"], item["mute"],
    ))
    try:
        payload = json.dumps(projection, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as error:
        raise BridgeError("VALIDATION_ERROR", "Graph state is not finite UTF-8 JSON.", status=409) from error
    if len(payload) > MAX_STATE_BYTES:
        raise BridgeError("BUDGET_EXCEEDED", "Graph state exceeds the revision budget.", status=409)
    return payload


def graph_revision(state: Mapping[str, Any]) -> str:
    return "g2:" + hashlib.sha256(canonical_graph(state)).hexdigest()
