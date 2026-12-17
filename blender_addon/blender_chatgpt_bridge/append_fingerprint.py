"""Canonical material fingerprints for append deduplication.

Pure module without relative imports: the isolated append worker loads it by
path as well. A fingerprint covers material settings, the node tree (nodes,
properties, socket defaults, links), node groups recursively and images by
content (packed) or by normalized path, size and modification time (external).
Names and session identifiers are never part of it. Anything that cannot be
serialized makes the material "not provable", which keeps it a separate copy.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any

MAX_DEPTH = 8
MAX_ITEMS = 20_000

# Identity, runtime and UI state that must not influence identity.
SKIP = {
    "rna_type", "name", "name_full", "session_uid", "users", "use_fake_user", "use_extra_user", "is_evaluated",
    "original", "library", "library_weak_reference", "override_library", "preview", "tag", "is_runtime_data",
    "is_missing", "is_embedded_data", "is_library_indirect", "is_editmode", "id_type", "asset_data", "bl_rna",
    "location", "location_absolute", "width", "height", "dimensions", "select", "hide", "show_options",
    "show_preview", "show_texture", "show_expanded", "is_registered_node_type", "internal_links", "parent",
    "color_tag", "use_custom_color", "color", "label", "bl_idname", "bl_label", "bl_description", "bl_icon",
    "bl_static_type", "bl_width_default", "bl_width_min", "bl_width_max", "bl_height_default", "bl_height_min",
    "bl_height_max", "type", "inputs", "outputs", "nodes", "links", "interface", "node_tree", "grease_pencil",
    "animation_data", "paint_active_slot", "texture_paint_images", "texture_paint_slots", "is_grease_pencil",
    "warning_propagation", "is_active_output", "identifier", "is_linked", "is_unavailable", "is_multi_input",
    "link_limit", "enabled", "display_shape", "is_icon_visible", "is_output", "node", "is_hidden",
    "is_inactive", "show_expanded", "hide_value", "description", "is_panel_toggle",
}
# Node colour and label are visual only; is_active_output decides the render output, so it is added explicitly.


class NotProvable(Exception):
    """The material cannot be described completely."""


class _Walker:
    def __init__(self, image_key, group_key) -> None:
        self.items = 0
        self.image_key = image_key
        self.group_key = group_key

    def tick(self) -> None:
        self.items += 1
        if self.items > MAX_ITEMS:
            raise NotProvable("too_large")

    def value(self, struct: Any, prop: Any, depth: int) -> Any:
        self.tick()
        kind = prop.type
        raw = getattr(struct, prop.identifier)
        if kind in {"BOOLEAN", "INT", "FLOAT"}:
            if getattr(prop, "is_array", False) or getattr(prop, "array_length", 0):
                try:
                    return [round(float(v), 9) if kind == "FLOAT" else v for v in raw]
                except TypeError:
                    return [[round(float(x), 9) for x in row] for row in raw]
            return round(float(raw), 9) if kind == "FLOAT" else raw
        if kind == "STRING":
            return raw.hex() if isinstance(raw, (bytes, bytearray)) else raw
        if kind == "ENUM":
            return sorted(raw) if isinstance(raw, set) else raw
        if kind == "POINTER":
            if raw is None:
                return None
            identifier = raw.rna_type.identifier if hasattr(raw, "rna_type") else ""
            if hasattr(raw, "session_uid") and hasattr(raw, "users") and not getattr(raw, "is_embedded_data", False):
                if identifier == "Image":
                    return {"image": self.image_key(raw)}
                if identifier in {"ShaderNodeTree", "GeometryNodeTree", "CompositorNodeTree", "TextureNodeTree"}:
                    return {"group": self.group_key(raw)}
                raise NotProvable(f"id_{identifier}")
            return self.struct(raw, depth + 1)
        if kind == "COLLECTION":
            return [self.struct(item, depth + 1) for item in raw]
        raise NotProvable(f"type_{kind}")

    def struct(self, struct: Any, depth: int) -> Any:
        if depth > MAX_DEPTH:
            raise NotProvable("too_deep")
        out = {}
        for prop in struct.bl_rna.properties:
            name = prop.identifier
            if name in SKIP:
                continue
            try:
                out[name] = self.value(struct, prop, depth)
            except NotProvable:
                raise
            except (AttributeError, RuntimeError, TypeError, ValueError) as error:
                raise NotProvable(f"property_{name}") from error
        return out

    def tree(self, tree: Any, depth: int) -> Any:
        nodes = []
        for node in sorted(tree.nodes, key=lambda n: n.name):
            self.tick()
            entry = {"name": node.name, "kind": node.bl_idname, "props": self.struct(node, depth + 1),
                     "active_output": bool(getattr(node, "is_active_output", False)),
                     "inputs": [self.socket(s, depth) for s in node.inputs],
                     "outputs": [self.socket(s, depth) for s in node.outputs]}
            group = getattr(node, "node_tree", None)
            if group is not None:
                entry["group"] = self.group_key(group)
            nodes.append(entry)
        links = sorted([link.from_node.name, link.from_socket.identifier, link.to_node.name,
                        link.to_socket.identifier, bool(link.is_muted)] for link in tree.links)
        interface = []
        if hasattr(tree, "interface"):
            for item in tree.interface.items_tree:
                self.tick()
                interface.append([item.item_type, getattr(item, "in_out", ""), getattr(item, "socket_type", ""),
                                  getattr(item, "identifier", "")])
        return {"kind": tree.bl_idname, "nodes": nodes, "links": links, "interface": interface}

    def socket(self, socket: Any, depth: int) -> Any:
        self.tick()
        entry: dict[str, Any] = {"id": socket.identifier, "kind": socket.bl_idname}
        if hasattr(socket, "default_value"):
            prop = socket.bl_rna.properties.get("default_value")
            if prop is not None:
                entry["default"] = self.value(socket, prop, depth + 1)
        return entry


def image_key(image: Any) -> Any:
    packed = getattr(image, "packed_file", None)
    base = {"source": image.source, "colorspace": getattr(image.colorspace_settings, "name", ""),
            "alpha": getattr(image, "alpha_mode", "")}
    if packed is not None:
        return {**base, "packed": hashlib.sha256(bytes(packed.data)).hexdigest()}
    if image.source in {"GENERATED"}:
        return {**base, "generated": [image.generated_type, list(image.generated_color), image.generated_width,
                                      image.generated_height, image.use_generated_float]}
    if image.source in {"FILE", "SEQUENCE", "TILED"}:
        import bpy

        path = bpy.path.abspath(image.filepath, library=image.library)
        try:
            info = os.stat(path)
        except OSError as error:
            raise NotProvable("image_missing") from error
        return {**base, "path": os.path.normcase(os.path.normpath(path)), "bytes": info.st_size,
                "mtime_ns": info.st_mtime_ns}
    raise NotProvable(f"image_{image.source}")


def _describe_group(tree: Any, seen: dict[int, Any]) -> str:
    key = tree.session_uid
    if key in seen:
        if seen[key] is None:
            raise NotProvable("group_cycle")
        return seen[key]
    seen[key] = None
    walker = _Walker(image_key, lambda group: _describe_group(group, seen))
    try:
        digest = _digest(walker.tree(tree, 0))
    except TypeError as error:
        raise NotProvable("group_unserializable") from error
    seen[key] = digest
    return digest


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def material_fingerprint(material: Any) -> tuple[str | None, str | None]:
    """Return (sha256, None) or (None, reason) when identity cannot be proven."""
    seen: dict[int, Any] = {}
    walker = _Walker(image_key, lambda group: _describe_group(group, seen))
    try:
        description = {"settings": walker.struct(material, 0)}
        if material.node_tree is not None:
            description["tree"] = walker.tree(material.node_tree, 0)
        if getattr(material, "grease_pencil", None) is not None:
            raise NotProvable("grease_pencil_material")
        digest = _digest(description)
    except NotProvable as error:
        return None, str(error) or "not_provable"
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None, "not_provable"
    return digest, None
