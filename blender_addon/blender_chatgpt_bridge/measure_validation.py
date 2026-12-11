"""Validate Measure inputs independently of Blender and the MCP adapter."""
from __future__ import annotations

import re

from .protocol import BridgeError
from .validation import _allowed, _enum, _int, _name, _number, _vec3


def _fail(message):
    raise BridgeError("VALIDATION_ERROR", message, status=400)


def _mapping(value):
    if not isinstance(value, dict):
        _fail("Expected an object.")
    return value


def _endpoint(value):
    item = _mapping(value)
    if set(item) == {"object"}:
        return {"object": _name(item["object"])}
    if set(item) == {"point"}:
        return {"point": _vec3(item["point"], "point")}
    _fail("Each endpoint must contain exactly one object or point.")


def _targets(value, maximum):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        _fail(f"Expected 1 to {maximum} targets.")
    names = [_name(name) for name in value]
    if len(set(names)) != len(names):
        _fail("Targets must be unique.")
    return names


_FIELDS = {
    "bounds": {"targets", "frame"},
    "distance": {"a", "b", "tolerance"},
    "raycast": {"targets", "origin", "direction", "max_distance", "mode", "max_hits"},
    "closest_point": {"target", "point", "max_distance"},
    "intersects": {"a", "b", "tolerance"},
    "element_stats": {"target"},
}


def _query(value):
    item = _mapping(value)
    kind = item.get("type")
    if not isinstance(kind, str) or kind not in _FIELDS:
        _fail("Unsupported measure query type.")
    _allowed(item, {"id", "type", "geometry"} | _FIELDS[kind])
    if any(value is None for value in item.values()):
        _fail("Query fields must not be null.")
    for key in ("geometry", "frame", "mode"):
        if key in item and not isinstance(item[key], str):
            _fail(f"{key} must be a string.")
    identifier = item.get("id")
    if not isinstance(identifier, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,32}", identifier) is None:
        _fail("Query ID must match [A-Za-z0-9_-]{1,32}.")
    result = {
        "id": identifier,
        "type": kind,
        "geometry": _enum(item.get("geometry"), "geometry", {"evaluated", "base"}, "evaluated"),
    }
    if kind in {"bounds", "raycast"}:
        result["targets"] = _targets(item.get("targets"), 16 if kind == "bounds" else 8)
    if kind in {"closest_point", "element_stats"}:
        result["target"] = _name(item.get("target"))
    if kind in {"distance", "intersects"}:
        validate = _endpoint if kind == "distance" else _name
        result.update(a=validate(item.get("a")), b=validate(item.get("b")),
                      tolerance=_number(item.get("tolerance"), "tolerance", 1e-6, 0.1, 1e-5))
    if kind == "bounds":
        result["frame"] = _enum(item.get("frame"), "frame", {"world", "object_axes"}, "world")
    if kind == "raycast":
        result.update(origin=_vec3(item.get("origin"), "origin"),
                      direction=_vec3(item.get("direction"), "direction"),
                      mode=_enum(item.get("mode"), "mode", {"first", "all"}, "first"),
                      max_hits=_int(item.get("max_hits"), "max_hits", 1, 16, 16))
    if kind == "closest_point":
        result["point"] = _vec3(item.get("point"), "point")
    if "max_distance" in item:
        maximum = _number(item["max_distance"], "max_distance", 0, 2_000_000)
        if maximum == 0:
            _fail("Maximum distance must be positive.")
        result["max_distance"] = maximum
    return result


def validate_measure(args):
    _allowed(args, {"queries"})
    queries = args.get("queries")
    if not isinstance(queries, list) or not 1 <= len(queries) <= 16:
        _fail("Expected 1 to 16 measure queries.")
    normalized = [_query(query) for query in queries]
    if len({query["id"] for query in normalized}) != len(normalized):
        _fail("Query IDs must be unique.")
    return {"queries": normalized}
