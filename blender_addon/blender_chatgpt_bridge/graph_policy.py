"""Default-deny validation for H9 shader authoring."""

from __future__ import annotations

import json
import math
import re
from collections import deque
from functools import lru_cache
from pathlib import Path

from .graph_codec import MAX_LINKS, MAX_NODES
from .protocol import BridgeError

_NODE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_ .-]{0,62}")
_PROPERTY_TEXT = re.compile(r"[A-Za-z0-9_ .-]{0,63}")
_CONVERTIBLE = frozenset({"VALUE", "INT", "BOOLEAN", "VECTOR", "RGBA"})


@lru_cache(maxsize=1)
def _nodes():
    packaged = Path(__file__).with_name("shader-authoring-allowlist.json")
    path = packaged if packaged.is_file() else Path(__file__).resolve().parents[2] / "contract" / packaged.name
    return json.loads(path.read_text(encoding="utf-8"))["nodes"]


def authoring_supported(node_type: str) -> bool:
    return node_type in _nodes()


def node_rule(node_type: str, target_kind: str) -> dict:
    item = _nodes().get(node_type)
    if item is None or target_kind not in item["kinds"]:
        raise BridgeError("NODE_TYPE_NOT_ALLOWED", "Node type is not enabled for this shader tree.", status=409,
                          details={"node_type": node_type, "target_kind": target_kind})
    return item


def check_node_name(name: str) -> None:
    if not isinstance(name, str) or not _NODE_NAME.fullmatch(name):
        raise BridgeError("VALIDATION_ERROR", "Invalid graph node name.", status=409)


def _number(value, rule):
    return type(value) in (float, int) and rule["minimum"] <= value <= rule["maximum"] and math.isfinite(value)


def _valid_value(value, rule):
    kind = rule["type"]
    if kind == "ENUM":
        return isinstance(value, str) and value in rule["choices"]
    if kind == "BOOLEAN":
        return type(value) is bool
    if kind == "STRING":
        return isinstance(value, str) and _PROPERTY_TEXT.fullmatch(value) is not None
    if kind in {"FLOAT", "VALUE", "INT"}:
        return (kind != "INT" or type(value) is int) and _number(value, rule)
    if kind in {"VECTOR", "RGBA"}:
        return (isinstance(value, (list, tuple)) and len(value) == rule["size"]
                and all(_number(part, rule) for part in value)
                and (kind != "RGBA" or value[3] <= 1))
    return False


def check_property(rule: dict, name: str, value) -> None:
    prop = rule["properties"].get(name)
    if prop is None:
        hint = "Use socket 'Image' with image_name in values." if name.lower() == "image" else "Node property is not enabled for authoring."
        raise BridgeError("NODE_PROPERTY_NOT_ALLOWED", hint, status=409,
                          details={"property": name})
    if not _valid_value(value, prop):
        raise BridgeError("VALIDATION_ERROR", "Node property value is invalid.", status=409,
                          details={"property": name})


def check_socket_value(rule: dict, direction: str, identifier: str, value) -> None:
    socket = rule[direction].get(identifier)
    if socket is None or not socket.get("writable"):
        raise BridgeError("SOCKET_NOT_FOUND", "Writable socket identifier not found.", status=409,
                          details={"socket": identifier})
    if not _valid_value(value, socket):
        raise BridgeError("VALIDATION_ERROR", "Socket value is outside its allowed type or range.", status=409,
                          details={"socket": identifier})


def check_link_types(source: str, destination: str) -> None:
    compatible = ((source in _CONVERTIBLE and destination in _CONVERTIBLE)
                  or (source == destination and source in {"SHADER", "STRING"}))
    if not compatible:
        raise BridgeError("LINK_INVALID", "Socket types cannot be linked.", status=409,
                          details={"source_type": source, "destination_type": destination})


def check_acyclic(node_names, edges) -> None:
    """Check all links, including pre-existing links to nodes outside the authoring policy."""
    successors = {name: [] for name in node_names}
    if len(successors) > MAX_NODES or len(edges) > MAX_LINKS:
        raise BridgeError("GRAPH_LIMIT_EXCEEDED", "Graph exceeds the node or link limit.", status=409)
    incoming = dict.fromkeys(successors, 0)
    for source, destination in edges:
        if source not in successors or destination not in successors:
            raise BridgeError("LINK_INVALID", "Link references a missing graph node.", status=409)
        successors[source].append(destination)
        incoming[destination] += 1
    ready = deque(name for name, count in incoming.items() if not count)
    visited = 0
    while ready:
        source = ready.popleft()
        visited += 1
        for destination in successors[source]:
            incoming[destination] -= 1
            if not incoming[destination]:
                ready.append(destination)
    if visited != len(successors):
        raise BridgeError("GRAPH_CYCLE", "Shader links would form a cycle.", status=409)
