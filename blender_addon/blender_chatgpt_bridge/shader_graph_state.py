"""Read Blender ShaderNodeTree state for the H9 revision and inspection APIs."""

from __future__ import annotations

import hashlib
import json

from .graph_codec import MAX_GROUP_DEPTH, MAX_LINKS, MAX_NODES, graph_revision
from .graph_policy import authoring_supported, node_rule
from .protocol import BridgeError
from .shader_capabilities import read_value, value_type

_MATERIAL_SETTINGS = (
    "surface_render_method", "displacement_method", "use_backface_culling",
    "use_backface_culling_shadow", "use_transparent_shadow", "thickness_mode", "pass_index",
)


def _socket_values(sockets, permitted, dynamic):
    result = {}
    for socket in sockets:
        rule = permitted.get(socket.identifier)
        if not dynamic and (not rule or not rule.get("writable")):
            continue
        kind = value_type(socket, socket.bl_rna.properties.get("default_value"))
        readable, value = read_value(socket, kind)
        if readable:
            result[socket.identifier] = value
    return result


def _image_state(image):
    if image is None:
        return None
    metadata = {
        "name": image.name, "colorspace": image.colorspace_settings.name,
        "alpha_mode": image.alpha_mode, "source": image.source, "size": list(image.size),
    }
    # Bind the image's configured source through a digest without exporting its path.
    source = image.get("bridge_image_sha256") or image.filepath
    metadata["source_digest"] = hashlib.sha256(json.dumps(
        [source, metadata], sort_keys=True, ensure_ascii=False
    ).encode()).hexdigest()
    return metadata


def _special_state(node):
    if node.bl_idname == "ShaderNodeValToRGB":
        ramp = node.color_ramp
        return {"ramp": {
            "interpolation": ramp.interpolation,
            "color_mode": ramp.color_mode,
            "hue_interpolation": ramp.hue_interpolation,
            "elements": [[element.position, list(element.color)] for element in ramp.elements],
        }}
    if node.bl_idname == "ShaderNodeRGBCurve":
        mapping = node.mapping
        return {"curve": {
            "clip": [mapping.use_clip, mapping.clip_min_x, mapping.clip_min_y, mapping.clip_max_x, mapping.clip_max_y],
            "curves": [[[list(point.location), point.handle_type] for point in curve.points]
                       for curve in mapping.curves],
        }}
    if node.bl_idname in {"ShaderNodeTexImage", "ShaderNodeTexEnvironment"}:
        return {"image": _image_state(node.image)}
    return {}


def _interface_state(tree):
    result = []
    for item in tree.interface.items_tree:
        if item.item_type != "SOCKET":
            continue
        entry = {"name": item.name, "identifier": item.identifier, "direction": item.in_out, "type": item.socket_type}
        for name in ("default_value", "min_value", "max_value"):
            value = getattr(item, name, None)
            if isinstance(value, (bool, int, float, str)):
                entry[name] = value
            elif type(value).__name__ in {"Vector", "Color", "bpy_prop_array"}:
                entry[name] = list(value)
        result.append(entry)
    return result


def snapshot_graph(tree, target_kind, *, material=None, excluded=()):
    """Project graph state without mutating scenes or loading image pixels."""
    active = set()
    group_revisions = {}

    def visit(current, kind, depth):
        pointer = current.as_pointer()
        if pointer in active:
            raise BridgeError("GRAPH_CYCLE", "Shader groups contain a recursive reference.", status=409)
        if depth > MAX_GROUP_DEPTH:
            raise BridgeError("GRAPH_LIMIT_EXCEEDED", "Shader groups exceed the nesting limit.", status=409)
        live = [node for node in current.nodes if depth or node.as_pointer() not in excluded]
        if len(live) > MAX_NODES or len(current.links) > MAX_LINKS:
            raise BridgeError("GRAPH_LIMIT_EXCEEDED", "Graph exceeds the node or link limit.", status=409)
        active.add(pointer)
        try:
            nodes = []
            for node in live:
                record = {"name": node.name, "type": node.bl_idname}
                if authoring_supported(node.bl_idname):
                    try:
                        rule = node_rule(node.bl_idname, kind)
                    except BridgeError as error:
                        if error.code != "NODE_TYPE_NOT_ALLOWED":
                            raise
                        rule = None
                    if rule is not None:
                        dynamic = node.bl_idname in {"ShaderNodeGroup", "NodeGroupInput", "NodeGroupOutput", "NodeReroute"}
                        record.update(
                            label=node.label, mute=bool(node.mute),
                            parent=node.parent.name if node.parent else None,
                            location=list(node.location),
                            props={name: getattr(node, name) for name in rule["properties"] if hasattr(node, name)},
                            inputs=_socket_values(node.inputs, rule["inputs"], dynamic),
                            outputs=_socket_values(node.outputs, rule["outputs"], dynamic),
                        )
                        record.update(_special_state(node))
                        if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
                            group = node.node_tree
                            # The same group's descendants can have a different depth budget
                            # when it is reached from a different branch.
                            key = (group.as_pointer(), depth)
                            if key not in group_revisions:
                                group_revisions[key] = graph_revision(visit(group, "node_group", depth + 1))
                            record["group"] = {"name": group.name, "revision": group_revisions[key]}
                nodes.append(record)
            links = [
                {"from_node": link.from_node.name, "from_socket": link.from_socket.identifier,
                 "to_node": link.to_node.name, "to_socket": link.to_socket.identifier, "mute": bool(link.is_muted)}
                for link in current.links
            ]
            return {"tree_name": current.name, "tree_type": current.bl_idname, "nodes": nodes, "links": links,
                    **({"interface": _interface_state(current)} if kind == "node_group" else {})}
        finally:
            active.remove(pointer)

    if tree is None:
        return None
    state = visit(tree, target_kind, 0)
    if material is not None:
        state["settings"] = {name: getattr(material, name) for name in _MATERIAL_SETTINGS if hasattr(material, name)}
        state["settings"]["viewport_color"] = list(material.diffuse_color)
        state["settings"]["material_name"] = material.name
        state["settings"]["fake_user"] = bool(material.use_fake_user)
    return state
