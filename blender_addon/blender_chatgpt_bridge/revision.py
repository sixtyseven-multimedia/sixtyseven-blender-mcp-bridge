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
MODIFIER_TYPES = {"BEVEL", "SUBSURF", "SOLIDIFY", "MIRROR"}
MAX_DIGEST_BYTES = 16 * 1024 * 1024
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

    def hex(self):
        return self.hash.hexdigest()


def _attribute(digest, attribute):
    field = ATTRIBUTE_VALUE.get(attribute.data_type)
    if field is None:
        raise BridgeError("GEOMETRY_REJECTED", "Unsupported durable geometry attribute type.", status=409)
    digest.add((attribute.name, attribute.domain, attribute.data_type, len(attribute.data)))
    for datum in attribute.data:
        digest.add(getattr(datum, field))


def mesh_revision(mesh):
    if len(mesh.attributes) > MAX_ATTRIBUTES:
        raise BridgeError("BUDGET_EXCEEDED", "Too many mesh attributes for revision.", status=409)
    digest = _Digest("mesh/v2")
    digest.add((len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)))
    for vert in mesh.vertices:
        digest.add((vert.co, sorted((group.group, group.weight) for group in vert.groups)))
    for edge in mesh.edges:
        digest.add(edge.vertices)
    for face in mesh.polygons:
        digest.add((face.vertices, face.use_smooth, face.material_index))
    for attribute in sorted(mesh.attributes, key=lambda a: a.name):
        if attribute.name not in TRANSIENT_ATTRIBUTES and not attribute.name.startswith("mcp_tag_"):
            _attribute(digest, attribute)
    digest.add(mesh.has_custom_normals)
    if mesh.has_custom_normals:
        for normal in mesh.corner_normals:
            digest.add(normal.vector)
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
