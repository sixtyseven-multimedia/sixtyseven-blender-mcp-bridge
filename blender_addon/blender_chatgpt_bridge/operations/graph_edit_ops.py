"""Journaled Blender operations for the shader graph patch adapter."""
from __future__ import annotations

import math
from collections.abc import Callable

from ..graph_codec import MAX_GROUP_DEPTH
from ..graph_policy import (
    check_acyclic, check_link_types, check_property, check_socket_value, node_rule,
)
from ..protocol import BridgeError
from ..shader_bindings import missing_uv

INTERFACE_TYPES = {
    "float": "NodeSocketFloat", "integer": "NodeSocketInt", "boolean": "NodeSocketBool",
    "vector": "NodeSocketVector", "color": "NodeSocketColor", "shader": "NodeSocketShader",
    "string": "NodeSocketString",
}


def fail(code, message, **details):
    raise BridgeError(code, message, status=409, details=details or None)


def material_node(material, kind):
    """Resolve implicit material targets without trusting translated or user-defined names."""
    matches = [node for node in material.node_tree.nodes if node.bl_idname == kind]
    if kind == "ShaderNodeOutputMaterial":
        matches = [node for node in matches if node.is_active_output]
    if len(matches) != 1:
        fail("VALIDATION_ERROR", "Expected one unambiguous material node.", node_type=kind)
    return matches[0]


def capture(value):
    if type(value) in (str, bool, int, float) or value is None or hasattr(value, "as_pointer"):
        return value
    return tuple(value)


def matches(actual, expected):
    actual = capture(actual)
    if isinstance(expected, (list, tuple)):
        return len(actual) == len(expected) and all(matches(a, b) for a, b in zip(actual, expected))
    if type(expected) in (float, int):
        return math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-7)
    return actual == expected


def set_field(obj, field, value, undo):
    old = capture(getattr(obj, field))
    if matches(old, value):
        return

    def restore():
        setattr(obj, field, old)
        if capture(getattr(obj, field)) != old:
            raise RuntimeError(f"Exact RNA rollback failed for {field}")

    undo.append(restore)
    setattr(obj, field, value)
    if not matches(getattr(obj, field), value):
        fail("BLENDER_CONTEXT_ERROR", "Blender did not retain the requested value.", field=field)


def socket_of(node, direction, identifier):
    found = [socket for socket in getattr(node, direction) if socket.identifier == identifier]
    if len(found) != 1 or not found[0].enabled or found[0].is_unavailable:
        fail("SOCKET_NOT_FOUND", "An enabled socket identifier was not found.", node=node.name, socket=identifier)
    return found[0]


class NodeOperations:
    def __init__(self, tree, kind, bpy, original=None):
        self.tree = tree
        self.kind = kind
        self.bpy = bpy
        self.original = original if original is not None else tree
        self.created = []
        self.removed = []
        self._hidden = set()

    def node(self, name):
        node = self.tree.nodes.get(name)
        if node is None or node.as_pointer() in self._hidden:
            fail("VALIDATION_ERROR", "Graph node was not found.", node=name)
        self.rule(node)
        return node

    def rule(self, node):
        try:
            return node_rule(node.bl_idname, self.kind)
        except BridgeError as error:
            if error.code == "NODE_TYPE_NOT_ALLOWED":
                fail("UNSUPPORTED_NODES_PRESENT", "The patch touches a non-authoring node.", node=node.name)
            raise

    def apply(self, operation, undo: list[Callable[[], None]]):
        action = operation["op"]
        if action == "add_node":
            self.add(operation, undo)
        elif action in {"set_node", "set_frame"}:
            self.set_node(operation, undo, frame=action == "set_frame")
        elif action == "set_values":
            self.set_values(self.node(operation["node"]), operation["values"], undo)
        elif action in {"link", "unlink"}:
            self.link(operation, undo, remove=action == "unlink")
        elif action == "remove_node":
            self.remove(operation, undo)
        elif action == "set_ramp":
            self.set_ramp(operation, undo)
        elif action == "set_curve":
            self.set_curve(operation, undo)
        elif action == "set_interface":
            self.set_interface(operation, undo)

    def add(self, operation, undo):
        name, kind = operation["node"], operation["type"]
        node_rule(kind, self.kind)
        node = self.tree.nodes.get(name)
        if node is not None:
            if node.bl_idname != kind or operation.get("if_exists", "reuse") == "error":
                fail("TARGET_ALREADY_EXISTS", "A different or disallowed node occupies the requested name.", node=name)
        else:
            if kind in {"ShaderNodeOutputMaterial", "ShaderNodeOutputWorld"}:
                self.preserve_active_outputs(kind, undo)
            node = self.tree.nodes.new(kind)
            undo.append(lambda: self.tree.nodes.remove(node))
            node.name = name
            if node.name != name:
                fail("TARGET_ALREADY_EXISTS", "Blender could not retain the requested node name.", node=name)
            self.created.append(name)
        self.set_node(operation, undo, node=node)
        if "values" in operation:
            self.set_values(node, operation["values"], undo)

    def set_node(self, operation, undo, *, frame=False, node=None):
        if node is None:
            node = self.node(operation["node"])
        if frame and node.bl_idname != "NodeFrame":
            fail("NODE_TYPE_NOT_ALLOWED", "set_frame requires a frame node.", node=node.name)
        rule = self.rule(node)
        if "group_name" in operation:
            if node.bl_idname != "ShaderNodeGroup":
                fail("NODE_PROPERTY_NOT_ALLOWED", "Only group instances accept a group reference.", node=node.name)
            group = self.bpy.data.node_groups.get(operation["group_name"])
            if group is None or group.bl_idname != "ShaderNodeTree" or group.library is not None:
                fail("VALIDATION_ERROR", "The group reference must resolve to a local shader group.")
            self.check_group(group, (), 1)
            if node.node_tree != group and node.node_tree is not None:
                # Blender discards instance sockets and their links when retargeted.
                fail("VALIDATION_ERROR", "Use a new group node to change an existing interface reference.")
            set_field(node, "node_tree", group, undo)
        if "parent" in operation:
            parent = self.node(operation["parent"]) if operation["parent"] else None
            if parent is not None and parent.bl_idname != "NodeFrame":
                fail("NODE_TYPE_NOT_ALLOWED", "A node parent must be an authoring frame.")
            current = parent
            while current is not None:
                if current == node:
                    fail("GRAPH_CYCLE", "Frame parenting would form a cycle.")
                current = current.parent
            previous_parent, previous_location = node.parent, tuple(node.location)
            if previous_parent != parent:
                def restore_parent():
                    node.parent = previous_parent
                    node.location = previous_location
                    if node.parent != previous_parent or tuple(node.location) != previous_location:
                        raise RuntimeError("Exact parent/layout rollback failed")
                undo.append(restore_parent)
                node.parent = parent
                if node.parent != parent:
                    fail("BLENDER_CONTEXT_ERROR", "Blender did not retain the requested frame parent.")
        for field in ("label", "location", "mute"):
            if field in operation:
                set_field(node, field, operation[field], undo)
        for prop in operation.get("props", ()):
            key = prop["name"]
            value = next(value for name, value in prop.items() if name != "name")
            check_property(rule, key, value)
            if key == "uv_map" and value:
                missing = missing_uv(self.bpy, self.original, self.kind, value)
                if missing is not None:
                    fail("VALIDATION_ERROR", "UV map does not exist on the target meshes.",
                         uv_map=value, missing_objects=missing[:32])
            if key == "is_active_output":
                self.preserve_active_outputs(node.bl_idname, undo)
            set_field(node, key, value, undo)

    def preserve_active_outputs(self, kind, undo):
        flags = [(node, bool(node.is_active_output)) for node in self.tree.nodes if node.bl_idname == kind]

        def restore_flags():
            for node, flag in flags:
                if flag:
                    node.is_active_output = True
            for node, flag in flags:
                if not flag and node.is_active_output:
                    node.is_active_output = False
            if any(bool(node.is_active_output) != flag for node, flag in flags):
                raise RuntimeError("Exact active output rollback failed")

        undo.append(restore_flags)

    def check_group(self, group, parents, depth):
        pointer = group.as_pointer()
        if pointer in parents or group in (self.tree, self.original):
            fail("GRAPH_CYCLE", "Shader group reference would form a cycle.")
        if depth > MAX_GROUP_DEPTH:
            fail("GRAPH_LIMIT_EXCEEDED", "Shader groups exceed the nesting limit.")
        for node in group.nodes:
            if node.bl_idname == "ShaderNodeGroup" and node.node_tree is not None:
                self.check_group(node.node_tree, (*parents, pointer), depth + 1)

    def set_values(self, node, values, undo):
        rule = self.rule(node)
        for entry in values:
            identifier = entry["socket"]
            key, value = next((name, value) for name, value in entry.items() if name != "socket")
            if key == "image_name":
                if identifier != "Image" or node.bl_idname not in {"ShaderNodeTexImage", "ShaderNodeTexEnvironment"}:
                    fail("NODE_PROPERTY_NOT_ALLOWED", "Use socket 'Image' (case sensitive) on an allowed image texture node.")
                from .images import managed_image

                image = managed_image(self.bpy, value)
                set_field(node, "image", image, undo)
                continue
            directions = [direction for direction in ("inputs", "outputs")
                          if rule[direction].get(identifier, {}).get("writable")]
            if len(directions) != 1:
                fail("SOCKET_NOT_FOUND", "The writable socket identifier is missing or ambiguous.", socket=identifier)
            direction = directions[0]
            if key == "color" and len(value) == 3:
                value = [*value, 1]
            check_socket_value(rule, direction, identifier, value)
            socket = socket_of(node, direction, identifier)
            if (direction == "inputs" and socket.is_linked) or socket.is_property_readonly("default_value"):
                fail("VALIDATION_ERROR", "A linked or read-only socket cannot be assigned.", socket=identifier)
            set_field(socket, "default_value", value, undo)

    def _remove_link(self, link, undo):
        tree = self.tree
        source, destination = link.from_socket, link.to_socket
        muted = link.is_muted

        def restore():
            existing = next((item for item in destination.links if item.from_socket == source), None)
            restored = existing if existing is not None else tree.links.new(source, destination, verify_limits=False)
            restored.is_muted = muted
            if restored.from_socket != source or restored.to_socket != destination or restored.is_muted != muted:
                raise RuntimeError("Exact link rollback failed")

        undo.append(restore)
        tree.links.remove(link)

    def link(self, operation, undo, *, remove):
        source_node, destination_node = self.node(operation["from_node"]), self.node(operation["to_node"])
        source = socket_of(source_node, "outputs", operation["from_socket"])
        destination = socket_of(destination_node, "inputs", operation["to_socket"])
        existing = list(destination.links)
        same = next((link for link in existing if link.from_socket == source), None)
        if remove:
            if same is not None:
                self._remove_link(same, undo)
            return
        if same is not None:
            return
        check_link_types(source.type, destination.type)
        if existing and not destination.is_multi_input:
            if not operation.get("replace"):
                fail("LINK_INVALID", "Replacing an occupied input requires replace:true.")
            for link in existing:
                self.rule(link.from_node)
                self._remove_link(link, undo)
        edges = [(link.from_node.name, link.to_node.name) for link in self.tree.links]
        check_acyclic([node.name for node in self.tree.nodes], [*edges, (source_node.name, destination_node.name)])
        created = self.tree.links.new(source, destination, verify_limits=False)
        undo.append(lambda: self.tree.links.remove(created))
        if not created.is_valid or created.from_socket != source or created.to_socket != destination:
            fail("LINK_INVALID", "Blender rejected the requested shader link.")

    def remove(self, operation, undo):
        from uuid import uuid4

        node = self.node(operation["node"])
        name = node.name
        pointer = node.as_pointer()
        for link in list(self.tree.links):
            if node in (link.from_node, link.to_node):
                self.rule(link.from_node)
                self.rule(link.to_node)
                self._remove_link(link, undo)
        for child in list(self.tree.nodes):
            if child.parent == node:
                self.set_node({"parent": ""}, undo, node=child)

        def restore():
            existing = self.tree.nodes.get(tombstone)
            if existing is None or existing.as_pointer() != pointer:
                raise RuntimeError("Deleted Blender node cannot be restored by renaming")
            existing.name = name
            if existing.name != name:
                raise RuntimeError("Exact removed-node name rollback failed")
            self._hidden.discard(pointer)

        tombstone = "H9Undo-" + uuid4().hex
        undo.append(restore)
        node.name = tombstone
        if node.name != tombstone:
            fail("BLENDER_CONTEXT_ERROR", "Could not stage node removal.")
        self._hidden.add(pointer)
        self.removed.append(name)

    def finish_removals(self):
        for node in list(self.tree.nodes):
            if node.as_pointer() in self._hidden:
                self.tree.nodes.remove(node)

    def set_ramp(self, operation, undo):
        node = self.node(operation["node"])
        if node.bl_idname != "ShaderNodeValToRGB":
            fail("NODE_TYPE_NOT_ALLOWED", "set_ramp requires a color ramp node.")
        ramp = node.color_ramp

        def describe():
            return [(element.position, tuple(element.color)) for element in ramp.elements]

        def write(entries):
            while len(ramp.elements) > len(entries):
                ramp.elements.remove(ramp.elements[-1])
            while len(ramp.elements) < len(entries):
                ramp.elements.new(entries[len(ramp.elements)][0])
            # Blender sorts elements in place; stored RNA wrappers can then refer
            # to another slot. Move left first, then right, without crossing.
            for index, (position, _) in enumerate(entries):
                if position < ramp.elements[index].position:
                    ramp.elements[index].position = position
            for index in range(len(entries) - 1, -1, -1):
                position = entries[index][0]
                if position > ramp.elements[index].position:
                    ramp.elements[index].position = position
            for index, (_, color) in enumerate(entries):
                ramp.elements[index].color = color

        old = describe()
        wanted = [(row["position"], tuple(row["color"])) for row in operation["ramp_elements"]]
        if not matches(old, wanted):
            def restore():
                write(old)
                if describe() != old:
                    raise RuntimeError("Exact color ramp rollback failed")
            undo.append(restore)
            write(wanted)
            if not matches(describe(), wanted):
                fail("BLENDER_CONTEXT_ERROR", "Blender did not retain the requested ramp.")
        if "ramp_interpolation" in operation:
            set_field(ramp, "interpolation", operation["ramp_interpolation"], undo)

    def set_curve(self, operation, undo):
        node = self.node(operation["node"])
        if node.bl_idname != "ShaderNodeRGBCurve":
            fail("NODE_TYPE_NOT_ALLOWED", "set_curve requires an RGB Curves node.")
        mapping = node.mapping
        points = mapping.curves[3].points

        def describe():
            return [(tuple(point.location), point.handle_type) for point in points]

        def write(entries):
            live = list(points)
            for point in live[1:-1]:
                points.remove(point)
            live = [live[0], *(points.new(*location) for location, _ in entries[1:-1]), live[-1]]
            for point, (location, handle) in zip(live, entries):
                point.location = location
                point.handle_type = handle
            mapping.update()

        old = describe()
        positions = [(row["x"], row["y"]) for row in operation["curve_points"]]
        if not matches([location for location, _ in old], positions):
            def restore():
                write(old)
                if describe() != old:
                    raise RuntimeError("Exact RGB curve rollback failed")
            undo.append(restore)
            write([(location, "AUTO") for location in positions])
            if not matches([location for location, _ in describe()], positions):
                fail("BLENDER_CONTEXT_ERROR", "Blender did not retain the requested curve points.")

    def set_interface(self, operation, undo):
        if self.kind != "node_group":
            fail("VALIDATION_ERROR", "Only shader groups have a writable interface.")
        interface = self.tree.interface
        for item in operation["interface_items"]:
            direction = item["in_out"].upper()
            name = item["name"]
            socket_type = INTERFACE_TYPES[item["socket_type"]]
            existing = [socket for socket in interface.items_tree
                        if socket.item_type == "SOCKET" and socket.name == name and socket.in_out == direction]
            if len(existing) > 1 or (existing and existing[0].socket_type != socket_type):
                fail("TARGET_ALREADY_EXISTS", "The interface socket name, direction or type conflicts.",
                     socket=name, direction=direction)
            if existing:
                socket = existing[0]
            else:
                socket = interface.new_socket(name=name, in_out=direction, socket_type=socket_type)
                undo.append(lambda socket=socket: interface.remove(socket))
                if socket.name != name:
                    fail("BLENDER_CONTEXT_ERROR", "Blender changed the requested interface name.")
            if item["socket_type"] not in {"float", "integer"}:
                continue
            # Expand the interval before narrowing it to avoid transient Blender clamping.
            lower = item.get("minimum", socket.min_value)
            upper = item.get("maximum", socket.max_value)
            default = item.get("default_number", socket.default_value)
            if not lower <= default <= upper:
                fail("VALIDATION_ERROR", "The resulting interface interval excludes its default.", socket=name)
            set_field(socket, "min_value", min(lower, socket.min_value), undo)
            set_field(socket, "max_value", max(upper, socket.max_value), undo)
            set_field(socket, "default_value", default, undo)
            set_field(socket, "min_value", lower, undo)
            set_field(socket, "max_value", upper, undo)
