"""Versioned digests for durable Blender mesh and evaluation state."""
from __future__ import annotations

import hashlib
import json

from .protocol import BridgeError

ATTRIBUTE_VALUE = {
    "FLOAT": "value", "INT": "value", "BOOLEAN": "value", "INT8": "value",
    "STRING": "value", "FLOAT_VECTOR": "vector", "FLOAT2": "vector",
    "INT32_2D": "value", "INT16_2D": "value", "QUATERNION": "value", "FLOAT4X4": "value",
    "FLOAT_COLOR": "color", "BYTE_COLOR": "color",
}
TRANSIENT_ATTRIBUTES = {
    ".select_vert", ".select_edge", ".select_poly", ".hide_vert", ".hide_edge", ".hide_poly",
    ".pn_vert", ".pn_edge", ".pn_poly",
}
MODIFIER_TYPES = {"BEVEL", "SUBSURF", "SOLIDIFY", "MIRROR", "WEIGHTED_NORMAL", "ARRAY", "WELD", "TRIANGULATE"}
MAX_DIGEST_BYTES = 1024 * 1024 * 1024
MAX_ATTRIBUTES = 128


def _value(value):
    if isinstance(value, bytes):
        return {"bytes": value.hex()}
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, set):
        return sorted(value)
    return [_value(item) for item in value]


class _Digest:
    def __init__(self, scope):
        self.hash = hashlib.sha256()
        self.size = 0
        self.add(scope)

    def add(self, value):
        raw = json.dumps(_value(value), separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
        self.size += len(raw) + 8
        if self.size > MAX_DIGEST_BYTES:
            raise BridgeError("BUDGET_EXCEEDED", "Revision data exceeds the digest budget.", status=409)
        self.hash.update(len(raw).to_bytes(8, "big"))
        self.hash.update(raw)

    def add_array(self, label, array):
        """Hash a numpy array as raw little-endian bytes; vectorised, no per-element Python work."""
        raw = array.tobytes()
        self.size += len(raw) + 16
        if self.size > MAX_DIGEST_BYTES:
            raise BridgeError("BUDGET_EXCEEDED", "Revision data exceeds the digest budget.", status=409)
        self.add((label, str(array.dtype), tuple(array.shape)))
        self.hash.update(len(raw).to_bytes(8, "big"))
        self.hash.update(raw)

    def hex(self):
        return self.hash.hexdigest()


def _np():
    import numpy
    return numpy


def _foreach(sequence, prop, dtype, width=1):
    np = _np()
    out = np.empty(len(sequence) * width, dtype=dtype)
    if len(out):
        sequence.foreach_get(prop, out)
    return out


_ATTRIBUTE_DTYPE = {"FLOAT": "float32", "INT": "int32", "BOOLEAN": "bool", "INT8": "int8", "FLOAT_VECTOR": "float32",
                    "FLOAT2": "float32", "INT32_2D": "int32", "INT16_2D": "int16", "FLOAT_COLOR": "float32", "BYTE_COLOR": "float32",
                    "QUATERNION": "float32", "FLOAT4X4": "float32"}
_ATTRIBUTE_WIDTH = {"FLOAT_VECTOR": 3, "FLOAT2": 2, "INT32_2D": 2, "INT16_2D": 2, "FLOAT_COLOR": 4, "BYTE_COLOR": 4,
                    "QUATERNION": 4, "FLOAT4X4": 16}


def _attribute(digest, attribute):
    field = ATTRIBUTE_VALUE.get(attribute.data_type)
    if field is None:
        raise BridgeError("GEOMETRY_REJECTED", "Unsupported durable geometry attribute type.", status=409)
    digest.add((attribute.name, attribute.domain, attribute.data_type, len(attribute.data)))
    if attribute.data_type == "STRING":
        for datum in attribute.data:
            digest.add(getattr(datum, field))
        return
    digest.add_array("attribute", _foreach(attribute.data, field, _ATTRIBUTE_DTYPE[attribute.data_type],
                                           _ATTRIBUTE_WIDTH.get(attribute.data_type, 1)))


def _has_vertex_groups(mesh):
    import bpy
    return any(obj.data is mesh and len(obj.vertex_groups) for obj in bpy.data.objects)


def mesh_revision(mesh):
    if len(mesh.attributes) > MAX_ATTRIBUTES:
        raise BridgeError("BUDGET_EXCEEDED", "Too many mesh attributes for revision.", status=409)
    digest = _Digest("mesh/v3")
    digest.add((len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)))
    digest.add_array("vertices", _foreach(mesh.vertices, "co", "float32", 3))
    if _has_vertex_groups(mesh):
        digest.add([sorted((group.group, group.weight) for group in vert.groups) for vert in mesh.vertices])
    digest.add_array("edges", _foreach(mesh.edges, "vertices", "int32", 2))
    digest.add_array("loop_total", _foreach(mesh.polygons, "loop_total", "int32"))
    digest.add_array("loop_vertex", _foreach(mesh.loops, "vertex_index", "int32"))
    digest.add_array("smooth", _foreach(mesh.polygons, "use_smooth", "bool"))
    digest.add_array("material", _foreach(mesh.polygons, "material_index", "int32"))
    for attribute in sorted(mesh.attributes, key=lambda a: a.name):
        if attribute.name not in TRANSIENT_ATTRIBUTES and not attribute.name.startswith("mcp_tag_"):
            _attribute(digest, attribute)
    digest.add(mesh.has_custom_normals)
    if mesh.has_custom_normals:
        digest.add_array("corner_normals", _foreach(mesh.corner_normals, "vector", "float32", 3))
    return digest.hex()


def tag_revision(mesh):
    if len(mesh.attributes) > MAX_ATTRIBUTES:
        raise BridgeError("BUDGET_EXCEEDED", "Too many mesh attributes for revision.", status=409)
    digest = _Digest("mesh-tags/v1")
    for attribute in sorted(mesh.attributes, key=lambda a: a.name):
        if attribute.name.startswith("mcp_tag_"):
            _attribute(digest, attribute)
    return digest.hex()


def _id(value):
    return value.session_uid if value is not None else None


def _bevel_profile(digest, profile):
    # The sampled segments are derived from the authored curve and modifier segment count.
    digest.add(("custom_profile", profile.preset, profile.use_clip,
                profile.use_sample_straight_edges, profile.use_sample_even_lengths,
                len(profile.points)))
    for point in profile.points:
        handle_types = (point.handle_type_1, point.handle_type_2)
        if "FREE" in handle_types or "ALIGN" in handle_types:
            # Blender RNA does not expose the authored coordinates of these handles.
            raise BridgeError("GEOMETRY_REJECTED", "Custom Bevel profiles with FREE or ALIGN handles are unsupported.", status=409)
        digest.add((point.location, *handle_types))


def _stack(digest, obj):
    for modifier in obj.modifiers:
        if modifier.type not in MODIFIER_TYPES:
            if modifier.show_viewport:
                raise BridgeError("GEOMETRY_REJECTED", "Unsupported modifier in object revision.", status=409)
            # Its ordered presence is known, but its parameters cannot affect viewport geometry.
            digest.add((modifier.name, modifier.type, False))
            continue
        digest.add((modifier.name, modifier.type))
        for prop in modifier.bl_rna.properties:
            key = prop.identifier
            if key in {"name", "type", "is_active", "execution_time", "persistent_uid"}:
                continue
            if prop.type in {"BOOLEAN", "INT", "FLOAT", "ENUM", "STRING"}:
                digest.add((key, getattr(modifier, key)))
        if modifier.type == "BEVEL" and modifier.show_viewport and modifier.profile_type == "CUSTOM":
            if modifier.custom_profile is None:
                raise BridgeError("GEOMETRY_REJECTED", "Custom Bevel profile is unavailable.", status=409)
            _bevel_profile(digest, modifier.custom_profile)


def object_revision(obj):
    digest = _Digest("object/v1")
    digest.add((mesh_revision(obj.data), obj.matrix_world, _id(obj.parent)))
    digest.add([(_id(slot.material), slot.link) for slot in obj.material_slots])
    digest.add([(group.index, group.name) for group in obj.vertex_groups])
    _stack(digest, obj)
    return digest.hex()


def base_geometry_revision(obj):
    """Fingerprint a base snapshot when the modifier stack cannot be fingerprinted."""
    digest = _Digest("base-geometry/v1")
    digest.add((mesh_revision(obj.data), obj.matrix_world))
    return digest.hex()


def evaluation_revision(obj, scene):
    own = object_revision(obj)
    digest = _Digest("evaluation/v1")
    digest.add(own)
    for index, modifier in enumerate(obj.modifiers):
        if modifier.type != "MIRROR" or not modifier.show_viewport:
            continue
        target = modifier.mirror_object
        if target is not None:
            if target == obj or scene.objects.get(target.name) != target or target.type not in {"MESH", "EMPTY"}:
                raise BridgeError("GEOMETRY_REJECTED", "Unsupported or unavailable mirror target.", status=409)
            if target.matrix_world.determinant() == 0:
                raise BridgeError("GEOMETRY_REJECTED", "Mirror target has a singular transform.", status=409)
        digest.add((index, "mirror_object", _id(target), None if target is None else target.matrix_world))
    return own, digest.hex()


def require_evaluation_revision(obj, scene, expected):
    _, current = evaluation_revision(obj, scene)
    if current != expected:
        raise BridgeError("REVISION_CONFLICT", "Evaluated geometry revision has changed.", status=409)
