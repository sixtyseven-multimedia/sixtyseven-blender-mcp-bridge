"""Bounded read-only shader capability operations."""

from ..graph_policy import authoring_supported
from ..protocol import BridgeError
from ..shader_capabilities import (
    registered_shader_types,
    node_capability,
    inspect_node,
)
from .material_inspection import _material, _page


def list_shader_capabilities(args, _context):
    types = registered_shader_types()
    page = _page(types, args)
    page["items"] = [
        node_capability(t) for t in page["items"]
    ]
    return page


def get_shader_capabilities(args, _context):
    material = _material(args["material_name"])
    tree = material.node_tree

    if tree is None:
        raise BridgeError(
            "VALIDATION_ERROR",
            "Material has no node tree.",
            status=409,
        )

    node = tree.nodes.get(args["node_name"])

    if node is None:
        raise BridgeError(
            "VALIDATION_ERROR",
            "Exact node name not found.",
            status=409,
        )

    if len(node.inputs) > 128 or len(node.outputs) > 128:
        raise BridgeError(
            "VALIDATION_ERROR",
            "Node socket inspection limit exceeded.",
            status=409,
        )

    sockets = inspect_node(material, node)

    result = {
        "material_name": material.name,
        "node_name": node.name,
        "node_type": node.bl_idname,
        "material_editable": getattr(material, "is_editable", None),
        "tree_editable": getattr(tree, "is_editable", None),
        **_page(sockets, args),
    }
    if args.get("include_authoring"):
        result["authoring_supported"] = authoring_supported(node.bl_idname)
    return result
