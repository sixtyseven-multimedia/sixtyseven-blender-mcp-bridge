"""Closed animation grammar shared by HTTP and main-thread validation."""
import math
import re
from uuid import UUID

from .protocol import BridgeError

AXES = {kind+"."+axis: (path, i) for kind, path in
        (("location", "location"), ("rotation", "rotation_euler")) for i, axis in enumerate("xyz")}
SCALE = {"scale."+axis: ("scale", i) for i,axis in enumerate("xyz")}
STAGING = {"light.energy", "camera.lens", "camera.focus_distance", "emission.strength"} | {
    group+".color."+component for group in ("light","emission") for component in "rgb"}
CHANNELS = set(AXES) | set(SCALE) | {"visible"} | STAGING
OPS = {
    "return_to_rest": ("", ""),
    "remove_look_at": ("camera", ""),
    "remove_handover": ("carrier", ""),
    "set_timeline": ("frame_start frame_end fps", ""),
    "create_carrier": ("name location", "rotation_euler parent"),
    "attach": ("object carrier", ""),
    "detach": ("object", ""),
    "delete_carrier": ("name", ""),
    "look_at": ("camera target", "up"),
    "set_channel": ("target channel keys", "repeat material_scope material_slot"),
    "couple": ("target channel source source_channel factor offset", ""),
    "uncouple": ("target channel", ""),
    "handover": ("carrier to frame", "local_pose"),
    "remove_channel": ("target channel", "material_scope material_slot"),
}


def require(ok, message="Invalid animation argument.", code="VALIDATION_ERROR"):
    if not ok:
        raise BridgeError(code, message)


def fields(d, required, optional=""):
    require(isinstance(d, dict) and set(required.split()) <= d.keys() <= set((required+" "+optional).split()))


def number(x):
    return type(x) in (float, int) and abs(x) <= 1e12 and math.isfinite(x)


def integer(x, low=1, high=3000):
    return type(x) is int and low <= x <= high


def name(x):
    require(isinstance(x, str) and x.strip() and "\0" not in x and len(x.encode()) <= 63)


def revision(x):
    require(isinstance(x, str) and re.fullmatch("[a-f0-9]{64}", x))


def array(x, maximum, minimum=1):
    require(isinstance(x, list) and minimum <= len(x) <= maximum)
    return x


def validate_op(op):
    require(isinstance(op, dict) and isinstance(op.get("type"), str) and op["type"] in OPS)
    required, optional = OPS[op["type"]]
    fields(op, "type "+required, optional)
    for k in ("name", "target", "carrier", "parent", "source", "to", "camera"):
        if k in op:
            name(op[k])
    if "object" in op:
        ref = op["object"]
        fields(ref, "name expected_object_revision")
        name(ref["name"])
        revision(ref["expected_object_revision"])
    for k in ("location", "rotation_euler"):
        if k in op:
            require(all(number(x) for x in array(op[k], 3, 3)))
    if "fps" in op:
        require(type(op["fps"]) is int and op["fps"] in (24, 25, 30, 50, 60))
        require(integer(op["frame_start"]) and integer(op["frame_end"]) and op["frame_start"] <= op["frame_end"],
                "Invalid timeline.", "TIMELINE_CONFLICT")
    if "channel" in op:
        require(isinstance(op["channel"], str) and op["channel"] in CHANNELS,
                "Channel is not supported.", "UNSUPPORTED_CHANNEL")
    if "up" in op:
        require(op["up"] in ("X","Y"))
    if op.get("channel","").startswith("emission."):
        require(op.get("material_scope") in ("shared","own") and integer(op.get("material_slot",0),0,63),
                "Specify own or shared material.")
    else:
        require("material_scope" not in op and "material_slot" not in op)
    if "repeat" in op:
        require(op["repeat"] in ("hold","continue"))
        if op["repeat"] == "continue":
            require(op["channel"] in AXES and len(array(op["keys"],64)) > 1)
    if op["type"] in ("couple", "uncouple"):
        require(op["channel"] in AXES, "Use a transform channel.", "UNSUPPORTED_CHANNEL")
    if op["type"] == "couple":
        require(isinstance(op["source_channel"], str) and op["source_channel"] in AXES)
        require(number(op["factor"]) and number(op["offset"]))
    if op["type"] == "handover":
        require(integer(op["frame"]))
        if "local_pose" in op:
            fields(op["local_pose"], "rotation_euler location")
            for v in op["local_pose"].values():
                require(all(number(x) for x in array(v,3,3)))
    last = 0
    for key in array(op["keys"], 64) if "keys" in op else ():
        fields(key, "frame value", "ease")
        require(integer(key["frame"]) and key["frame"] > last and number(key["value"]))
        last = key["frame"]
        require(key.get("ease", "linear") in ("constant", "linear", "ease_in", "ease_out", "ease_in_out"))
        if op["channel"] in SCALE:
            require(.001 <= key["value"] <= 1000, "Scale must be between 0.001 and 1000.")
        if op["channel"] in STAGING:
            low = 1 if op["channel"] == "camera.lens" else 0
            high = 1 if ".color." in op["channel"] else 5000 if op["channel"] == "camera.lens" else 1e6
            require(low <= key["value"] <= high, "Value outside staging range.")
        if op["channel"] == "visible":
            require(key["value"] in (0, 1) and key.get("ease", "constant") == "constant")


def validate(operation, d):
    if operation == "get_animation":
        fields(d, "", "offset limit targets")
        require(integer(d.get("offset", 0), 0, 2147483647) and integer(d.get("limit", 32), 1, 64))
        if "targets" in d:
            for x in array(d["targets"], 64):
                name(x)
        return d
    if operation == "evaluate_animation":
        fields(d, "expected_animation_revision frames objects", "pairs continuity")
        require(all(integer(x) for x in array(d["frames"], 64)))
        require(type(d.get("continuity", False)) is bool)
        for x in array(d["objects"], 32):
            name(x)
        for pair in array(d.get("pairs", []), 32, 0):
            fields(pair, "a b", "min_gap_m")
            name(pair["a"])
            name(pair["b"])
            require(pair["a"] != pair["b"] and number(pair.get("min_gap_m", 0)) and pair.get("min_gap_m", 0) >= 0)
    else:
        fields(d, "operation_id expected_session_id expected_animation_revision ops", "validate_only")
        require(type(d.get("validate_only", False)) is bool)
        require(isinstance(d["operation_id"], str) and re.fullmatch("[A-Za-z0-9_-]{1,64}", d["operation_id"]))
        try:
            require(str(UUID(str(d["expected_session_id"]))) == d["expected_session_id"])
        except ValueError:
            require(False)
        for i, op in enumerate(array(d["ops"], 32)):
            try:
                validate_op(op)
            except BridgeError as exc:
                exc.details = {"operation_index": i}
                raise
    revision(d["expected_animation_revision"])
    return d
