"""Strict, Blender-independent validation for shader graph patches."""
from __future__ import annotations

import json
import re
from uuid import UUID

from .graph_engine import MAX_OPERATIONS, MAX_PATCH_BYTES
from .graph_policy import check_node_name
from .protocol import BridgeError

FIELDS = {
    "add_node": ("node type", "if_exists group_name label location parent mute props values"),
    "set_node": ("node", "group_name label location parent mute props"),
    "set_values": ("node values", ""),
    "link": ("from_node from_socket to_node to_socket", "replace"),
    "unlink": ("from_node from_socket to_node to_socket", ""),
    "remove_node": ("node", ""),
    "set_ramp": ("node ramp_elements", "ramp_interpolation"),
    "set_curve": ("node curve_points", ""),
    "set_interface": ("interface_items", ""),
    "set_frame": ("node", "label location parent mute"),
}
TEXT = re.compile(r"[A-Za-z0-9_ .-]{0,63}")
REVISION = re.compile(r"g2:[0-9a-f]{64}")
OPERATION_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
BOOLEAN_FIELDS = {"mute", "replace", "validate_only", "create_if_missing"}
SOCKET_TYPES = {"float", "integer", "boolean", "vector", "color", "shader", "string"}


def invalid(message):
    raise BridgeError("VALIDATION_ERROR", message, status=400)


def record(data, required, optional=()):
    if not isinstance(data, dict):
        invalid("Graph records must be objects.")
    if not set(required) <= data.keys() or data.keys() - (set(required) | set(optional)):
        invalid("Graph record contains missing or unexpected fields.")
    return data


def string(value, maximum=128):
    if not isinstance(value, str) or not 1 <= len(value.encode("utf-16-le")) // 2 <= maximum or "\0" in value:
        invalid("Graph name or identifier is invalid.")


def number(value, lower=None, upper=None):
    if type(value) not in (int, float):
        invalid("Graph number is invalid.")
    if (lower is not None and value < lower) or (upper is not None and value > upper):
        invalid("Graph number exceeds the field limits.")


def array(items, minimum, maximum):
    if not isinstance(items, list) or not minimum <= len(items) <= maximum:
        invalid("Graph list length is invalid.")
    return items


def vector(items, minimum, maximum, lower=None, upper=None):
    for value in array(items, minimum, maximum):
        number(value, lower, upper)


def typed(rows, field, types, maximum):
    identifiers = set()
    for entry in array(rows, 1, maximum):
        record(entry, (field,), types)
        identifier = entry[field]
        string(identifier)
        if identifier in identifiers or len(entry) != 2:
            invalid("Typed graph entries require unique identifiers and one value.")
        identifiers.add(identifier)
        key = next(name for name in entry if name != field)
        value = entry[key]
        if key == "number":
            number(value)
        elif key == "color":
            vector(value, 3, 4)
        elif key == "vector":
            vector(value, 3, 3)
        elif key == "boolean":
            if type(value) is not bool:
                invalid("Graph boolean is invalid.")
        elif key == "text":
            if not isinstance(value, str) or not TEXT.fullmatch(value):
                invalid("Graph text is invalid.")
        else:
            string(value)


def validate_operation(entry):
    if not isinstance(entry, dict) or type(entry.get("op")) is not str or entry["op"] not in FIELDS:
        invalid("Unknown graph operation.")
    required, optional = FIELDS[entry["op"]]
    record(entry, ["op", *required.split()], optional.split())
    for name in {"node", "from_node", "to_node", "parent"} & entry.keys():
        if name != "parent" or entry[name] != "":
            check_node_name(entry[name])
    for name in {"type", "group_name", "from_socket", "to_socket"} & entry.keys():
        string(entry[name])
    for name in BOOLEAN_FIELDS & entry.keys():
        if type(entry[name]) is not bool:
            invalid("Graph boolean is invalid.")
    if "label" in entry and (not isinstance(entry["label"], str) or not TEXT.fullmatch(entry["label"])):
        invalid("Graph label is invalid.")
    if "location" in entry:
        vector(entry["location"], 2, 2)
    if "if_exists" in entry and entry["if_exists"] not in ("reuse", "error"):
        invalid("Unknown existing-node policy.")
    if "props" in entry:
        typed(entry["props"], "name", {"choice","number","boolean","text"}, 16)
    if "values" in entry:
        typed(entry["values"], "socket", {"number","vector","color","boolean","text","image_name"}, 48)
    if "ramp_interpolation" in entry and entry["ramp_interpolation"] not in ("CONSTANT", "LINEAR", "EASE", "CARDINAL", "B_SPLINE"):
        invalid("Unknown ramp interpolation.")
    if "ramp_elements" in entry:
        previous = -1
        for item in array(entry["ramp_elements"], 2, 32):
            record(item, ("position", "color"))
            number(item["position"], 0, 1)
            vector(item["color"], 4, 4, 0, 100)
            if item["position"] <= previous or item["color"][3] > 1:
                invalid("Ramp positions must increase strictly and color alpha must be between 0 and 1.")
            previous = item["position"]
    if "curve_points" in entry:
        previous = -1
        for item in array(entry["curve_points"], 2, 32):
            record(item, ("x","y"))
            number(item["x"], 0, 1)
            number(item["y"], 0, 1)
            if item["x"] <= previous:
                invalid("Curve positions must increase strictly.")
            previous = item["x"]
    if "interface_items" in entry:
        keys = set()
        for item in array(entry["interface_items"], 0, 64):
            record(item, ("name","in_out","socket_type"), ("default_number","minimum","maximum"))
            if not isinstance(item["name"], str) or not item["name"] or not TEXT.fullmatch(item["name"]):
                invalid("Invalid interface socket name.")
            if item["in_out"] not in ("input", "output") or type(item["socket_type"]) is not str or item["socket_type"] not in SOCKET_TYPES:
                invalid("Invalid interface socket type or direction.")
            key = (item["in_out"], item["name"])
            if key in keys:
                invalid("Duplicate interface socket name and direction.")
            keys.add(key)
            numeric = {"default_number","minimum","maximum"} & item.keys()
            if numeric and item["socket_type"] not in ("float", "integer"):
                invalid("Numeric defaults require a numeric interface socket.")
            for field in numeric:
                number(item[field], -10000, 10000)
                if item["socket_type"] == "integer" and type(item[field]) is not int:
                    invalid("Integer interface sockets require integer values.")
            lower, upper = item.get("minimum", -10000), item.get("maximum", 10000)
            if lower > upper or ("default_number" in item and not lower <= item["default_number"] <= upper):
                invalid("Interface socket interval is inconsistent.")


def validate_graph_patch(args):
    record(args, ("target_kind","ops"), ("target_name","expected_revision","validate_only","create_if_missing",
                                        "operation_id","expected_session_id"))
    try:
        payload = json.dumps(args, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    except (ValueError, TypeError, UnicodeError) as error:
        raise BridgeError("VALIDATION_ERROR", "Patch must be finite UTF-8 JSON.", status=400) from error
    if len(payload) > MAX_PATCH_BYTES:
        raise BridgeError("BUDGET_EXCEEDED", "Graph patch exceeds 256 KiB.", status=400)
    kind = args["target_kind"]
    if kind not in ("material","node_group","world"):
        invalid("Invalid graph target kind.")
    if kind != "world" or "target_name" in args:
        string(args.get("target_name"))
    for name in ("validate_only", "create_if_missing"):
        if name in args and type(args[name]) is not bool:
            invalid("Graph boolean is invalid.")
    create = args.get("create_if_missing", False)
    validate_only = args.get("validate_only", False)
    if kind == "world" and create:
        invalid("Worlds must already exist.")
    expected = args.get("expected_revision")
    if (not create or "expected_revision" in args) and (not isinstance(expected, str) or not REVISION.fullmatch(expected)):
        invalid("Supply a g2 revision for the target.")
    operation = args.get("operation_id")
    session = args.get("expected_session_id")
    if ("operation_id" in args or "expected_session_id" in args or not validate_only):
        if not isinstance(operation, str) or not OPERATION_ID.fullmatch(operation):
            invalid("Supply an operation ID and a session ID together.")
        try:
            if not isinstance(session, str) or str(UUID(session)) != session:
                invalid("Invalid session ID.")
        except ValueError:
            invalid("Invalid session ID.")
    for entry in array(args["ops"], 1, MAX_OPERATIONS):
        validate_operation(entry)
    return {**args, "create_if_missing": create, "validate_only": validate_only}


def choice(value, field, choices):
    if not isinstance(value, str) or value not in choices:
        invalid(f"{field} has an unsupported value.")
    return value
