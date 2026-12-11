"""Find material consumers and check named UV references."""
from .graph_codec import MAX_GROUP_DEPTH


def contains_group(tree, target, depth=0, seen=None):
    if tree is None or depth > MAX_GROUP_DEPTH:
        return False
    if tree == target:
        return True
    if seen is None:
        seen = set()
    key = (tree.as_pointer(), depth)
    if key in seen:
        return False
    seen.add(key)
    return any(contains_group(node.node_tree, target, depth + 1, seen)
               for node in tree.nodes if node.bl_idname == "ShaderNodeGroup")


def mesh_consumers(bpy, tree, kind):
    if kind == "world":
        return ()
    materials = {item for item in bpy.data.materials if contains_group(item.node_tree, tree)}
    return tuple(obj for obj in bpy.data.objects if obj.type == "MESH"
                 and any(slot.material in materials for slot in obj.material_slots))


def missing_uv(bpy, tree, kind, name):
    consumers = mesh_consumers(bpy, tree, kind)
    if not consumers:
        return None if kind != "world" and any(obj.type == "MESH" and obj.data.uv_layers.get(name) is not None
                                               for obj in bpy.context.scene.objects) else []
    missing = [obj.name for obj in consumers if obj.data.uv_layers.get(name) is None]
    return sorted(missing) if missing else None
