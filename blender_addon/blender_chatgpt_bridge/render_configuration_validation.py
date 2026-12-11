"""Validate the render configuration wire arguments."""
from uuid import UUID

from .graph_validation import choice, OPERATION_ID, invalid, record, string
from .material_slots_validation import check_digest
from .operations.render_configuration import ENGINE, FAST_GI, TRANSFORMS
from .validation import _bool, _int, _number

INTS = {
    "resolution_x": (4, 16384), "resolution_y": (4, 16384), "resolution_percentage": (1, 200),
    "cycles_samples": (1, 4096), "eevee_samples": (1, 1024),
    "cycles_max_bounces": (0, 64), "cycles_transmission_bounces": (0, 64), "cycles_transparent_bounces": (0, 64),
}
NUMBERS = {"exposure": (-10, 10), "gamma": (0.1, 5), "eevee_fast_gi_quality": (0, 1)}
ENUMS = {"engine": ENGINE, "view_transform": TRANSFORMS, "eevee_fast_gi_method": FAST_GI}
FLAGS = {"film_transparent", "cycles_denoise", "cycles_reflective_caustics", "cycles_refractive_caustics",
         "eevee_raytracing", "eevee_shadows", "eevee_fast_gi"}


def validate_render_configuration(args):
    action = args.get("action") if isinstance(args, dict) else None
    if action == "get":
        record(args, ("action",))
        return dict(args)
    if action != "set":
        invalid("Unknown render configuration action.")
    required = ("action", "expected_revision", "operation_id", "expected_session_id")
    record(args, required, INTS.keys() | NUMBERS.keys() | ENUMS.keys() | FLAGS | {"look"})
    if len(args) == len(required):
        invalid("Specify at least one render setting.")
    check_digest(args["expected_revision"])
    op = args["operation_id"]
    session = args["expected_session_id"]
    if not isinstance(op, str) or not OPERATION_ID.fullmatch(op):
        invalid("Invalid operation ID.")
    try:
        if not isinstance(session, str) or str(UUID(session)) != session:
            invalid("Invalid session ID.")
    except ValueError:
        invalid("Invalid session ID.")
    if "look" in args:
        string(args["look"], 80)
    for field in FLAGS & args.keys():
        _bool(args[field])
    for field in INTS.keys() & args.keys():
        _int(args[field], field, *INTS[field])
    for field in NUMBERS.keys() & args.keys():
        _number(args[field], field, *NUMBERS[field])
    for field in ENUMS.keys() & args.keys():
        choice(args[field], field, ENUMS[field])
    return dict(args)
