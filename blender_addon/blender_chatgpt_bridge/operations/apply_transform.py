"""Bake explicitly selected base-mesh transforms into a journaled variant."""
from . import mesh
from ..mesh_transaction import build_mesh_variant
from ..protocol import BridgeError
from ..revision import object_revision
from ..selection_validation import _enum, _object, _pattern, validate_revision
from ..validation import _allowed, _bool, _name, _vec3

_FLAGS = ("apply_location", "apply_rotation", "apply_scale")
_REV = ("expected_object_revision", "expected_mesh_revision")
_SESSION = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"


def validate_transform(args):
    value = _object(args)
    _allowed(value, {"name", "new_name", "origin_mode", "origin_point", "operation_id",
                    "expected_session_id", "write_mode", "retire_source", *_FLAGS, *_REV})
    out = {"name": _name(value.get("name")),
           "origin_mode": _enum(value.get("origin_mode", "keep"), "origin_mode", {"keep", "bounds_center", "point"}),
           "write_mode": _enum(value.get("write_mode", "new_object"), "write_mode", {"new_object"}),
           "operation_id": _pattern(value.get("operation_id"), r"[A-Za-z0-9_-]{1,64}", "Invalid operation ID."),
           "expected_session_id": _pattern(value.get("expected_session_id"), _SESSION, "Invalid session ID.")}
    out["retire_source"] = _bool(value.get("retire_source"), False)
    out.update({flag: _bool(value.get(flag), False) for flag in _FLAGS})
    out.update({key: validate_revision(value.get(key)) for key in _REV})
    if (out["origin_mode"] == "point") != ("origin_point" in value):
        raise BridgeError("VALIDATION_ERROR", "origin_point is required only with the point origin mode.")
    if "origin_point" in value:
        out["origin_point"] = _vec3(value["origin_point"], "origin_point")
    if "new_name" in value:
        out["new_name"] = _name(value["new_name"])
    if out["origin_mode"] == "keep" and not any(out[flag] for flag in _FLAGS):
        raise BridgeError("VALIDATION_ERROR", "Choose a transform component or an origin change.")
    if out["origin_mode"] != "keep" and out["apply_location"]:
        raise BridgeError("VALIDATION_ERROR", "Choose an origin change or apply_location.")
    return out


def _reject(message):
    raise BridgeError("GEOMETRY_REJECTED", message, status=409)


def apply_transform(args, _context):
    from mathutils import Matrix, Quaternion, Vector

    bpy = mesh._bpy()
    source = mesh._source(args["name"])
    bpy.context.view_layer.update()
    if source.data.users != 1 or source.data.use_fake_user or source.data.asset_data:
        _reject("Applying transforms requires a single-user mesh.")
    if source.modifiers or source.rigid_body or source.particle_systems:
        _reject("Applying base transforms requires a mesh without modifiers, rigid bodies or particles.")
    if source.parent and source.parent_type != "OBJECT":
        _reject("Applying transforms supports object parenting only.")
    if (source.delta_location.length_squared or (source.delta_scale - Vector((1, 1, 1))).length_squared
            or source.delta_rotation_euler.to_quaternion().angle > 1e-7
            or source.delta_rotation_quaternion.angle > 1e-7):
        _reject("Applying transforms requires identity delta transforms.")

    basis = source.matrix_basis.copy()
    if abs(basis.to_3x3().determinant()) <= 1e-12:
        _reject("Applying transforms requires nonzero scale.")
    rotation = source.rotation_euler.to_quaternion()
    if source.rotation_mode == "QUATERNION":
        rotation = source.rotation_quaternion.copy()
    elif source.rotation_mode == "AXIS_ANGLE":
        angle, *axis = source.rotation_axis_angle
        rotation = Quaternion(axis, angle)

    location = Vector() if args["apply_location"] else source.location.copy()
    if args["origin_mode"] == "bounds_center":
        if not len(source.data.vertices):
            _reject("Setting a bounds origin requires at least one vertex.")
        location = basis @ (sum((Vector(corner) for corner in source.bound_box), Vector()) / 8)
    elif args["origin_mode"] == "point":
        parent_frame = source.matrix_world @ basis.inverted()
        if abs(parent_frame.to_3x3().determinant()) <= 1e-12:
            _reject("Setting a world origin requires a nonzero parent scale.")
        location = parent_frame.inverted() @ Vector(args["origin_point"])

    retained_rotation = Quaternion() if args["apply_rotation"] else rotation
    retained_scale = Vector((1, 1, 1)) if args["apply_scale"] else source.scale.copy()
    residual = Matrix.LocRotScale(location, retained_rotation, retained_scale)
    bake = residual.inverted() @ basis
    flip = bake.to_3x3().determinant() < 0

    def change(data):
        data.transform(bake)
        if flip:
            data.flip_normals()

    def configure(target):
        target.location = location
        if args["apply_rotation"]:
            if target.rotation_mode == "QUATERNION":
                target.rotation_quaternion = retained_rotation
            elif target.rotation_mode == "AXIS_ANGLE":
                target.rotation_axis_angle = (0, 0, 0, 1)
            else:
                target.rotation_euler = (0, 0, 0)
        target.scale = retained_scale
        bpy.context.view_layer.update()

    result, revision, changes = build_mesh_variant(
        bpy, source, args["expected_mesh_revision"], change, mesh._check_geometry,
        new_name=args.get("new_name"), expected_object_revision=args["expected_object_revision"],
        configure_result=configure, retire_source=args["retire_source"])
    return {"name": result.name, "mesh_revision": revision, "object_revision": object_revision(result),
            "orientation_corrected": flip, "changes": changes}
