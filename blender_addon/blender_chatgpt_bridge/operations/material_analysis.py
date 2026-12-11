"""Read-only, deterministic material diagnostics against the H9 rule catalog."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path

from ..graph_codec import graph_revision, MAX_LINKS, MAX_NODES
from ..graph_policy import authoring_supported
from ..protocol import BridgeError
from ..shader_bindings import mesh_consumers
from ..shader_graph_state import snapshot_graph
from .graph_edit_ops import fail

OUTPUT = {"material": "ShaderNodeOutputMaterial", "world": "ShaderNodeOutputWorld", "node_group": "NodeGroupOutput"}
COSTLY = {"ShaderNodeBevel", "ShaderNodeAmbientOcclusion", "ShaderNodeRaycast"}
EEVEE_ONLY = {"ShaderNodeShaderToRGB", "ShaderNodeRaycast"}
COLOR_SOCKETS = {"Base Color", "Emission Color", "Tint", "Coat Tint", "Sheen Tint", "Specular Tint"}
DATA_SOCKETS = {"Roughness", "Metallic", "IOR", "Height", "Alpha", "Normal", "Strength", "Weight"}


@lru_cache(maxsize=1)
def rules():
    local = Path(__file__).resolve().parents[1] / "material-rules.json"
    path = local if local.is_file() else local.parents[2] / "contract" / local.name
    catalog = json.loads(path.read_text(encoding="utf-8"))
    return catalog["version"], {rule["id"]: rule for rule in catalog["rules"]}


def cyclic(nodes, links):
    pending = Counter()
    outgoing = defaultdict(list)
    for link in links:
        start, end = link.from_node.name, link.to_node.name
        pending[end] += 1
        outgoing[start].append(end)
    ready = [node.name for node in nodes if not pending[node.name]]
    count = 0
    while ready:
        node = ready.pop()
        count += 1
        for successor in outgoing[node]:
            pending[successor] -= 1
            if not pending[successor]:
                ready.append(successor)
    return count < len(nodes)


def socket_value(node, key, fallback):
    socket = node.inputs.get(key)
    return fallback if socket is None or socket.is_linked else socket.default_value


def dark_world(scene):
    world = scene.world
    if world is None:
        return True
    if world.node_tree is None:
        return max(world.color) <= 0
    return not any(node.bl_idname == "ShaderNodeBackground" and (
        socket_value(node, "Strength", 1) > 0
        and (node.inputs["Color"].is_linked or max(node.inputs["Color"].default_value[:3]) > 0))
        for node in world.node_tree.nodes)


def material_usage(bpy, material):
    object_count = slot_count = face_count = 0
    for obj in bpy.data.objects:
        indices = {index for index, slot in enumerate(obj.material_slots) if slot.material == material}
        if indices:
            object_count += 1
            slot_count += len(indices)
            if obj.type == "MESH":
                face_count += sum(poly.material_index in indices for poly in obj.data.polygons)
    return {"users": material.users, "objects": object_count, "slots": slot_count, "faces": face_count}


def principled(node, report):
    get = lambda key, fallback: socket_value(node, key, fallback)
    metallic = get("Metallic", None)
    roughness = get("Roughness", None)
    ior = get("IOR", None)
    base = get("Base Color", None)
    emission = get("Emission Color", None)
    strength = get("Emission Strength", None)
    transmission = get("Transmission Weight", 0)
    alpha = get("Alpha", 1)
    if metallic is not None and 0.05 < metallic < 0.95:
        report("PBR_METALLIC_MIX", node, "Metallic")
    if base is not None and metallic is not None:
        peak = max(base[:3])
        if (metallic <= 0.05 and (peak < 0.02 or peak > 0.9)) or (metallic >= 0.95 and peak < 0.35):
            report("PBR_BASE_RANGE", node, "Base Color")
    if metallic is not None and metallic < 0.95 and roughness is not None and roughness < 0.001:
        report("PBR_ZERO_ROUGHNESS", node, "Roughness")
    if metallic is not None and metallic < 0.05 and ior is not None and not 1 <= ior <= 3:
        report("PBR_IOR_RANGE", node, "IOR")
    if metallic is not None and metallic >= 0.95 and base is not None and max(base[:3]) < 0.02 and get("Coat Weight", 0) > 0:
        report("PBR_COAT_WITHOUT_BASE", node, "Coat Weight")
    if strength is not None and (strength > 100 or (strength > 0 and emission is not None and max(emission[:3]) < 0.001)):
        report("PBR_EMISSION", node, "Emission Strength")
    if transmission > 0.01 and alpha < 0.99:
        report("PBR_TRANSMISSION_ALPHA", node, "Alpha")


def analyze_tree(bpy, kind, owner, tree, args):
    version, catalog = rules()
    findings = []
    consumers = mesh_consumers(bpy, tree, kind)
    engine = bpy.context.scene.render.engine

    def report(rule_id, node=None, socket=None):
        rule = catalog[rule_id]
        item = {"rule_id": rule_id, "severity": rule["severity"], "message": rule["message"],
                "suggestion": rule["suggestion"]}
        if node is not None:
            item["node"] = node.name
        if socket is not None:
            item["socket"] = socket
        if item not in findings:
            findings.append(item)

    revision = None
    nodes = sorted(tree.nodes, key=lambda node: node.name) if tree is not None else []
    links = sorted(tree.links, key=lambda link: (link.from_node.name, link.to_node.name, link.to_socket.identifier)) if tree else []
    if len(nodes) > MAX_NODES or len(links) > MAX_LINKS:
        fail("GRAPH_LIMIT_EXCEEDED", "Graph exceeds the analysis node or link limit.")
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    for link in links:
        if not link.is_valid:
            report("GRAPH_INVALID_LINK", link.to_node, link.to_socket.identifier)
        if not link.is_muted:
            incoming[link.to_node.name].append(link)
            outgoing[link.from_node.name].append(link)
    outputs = [node for node in nodes if node.bl_idname == OUTPUT[kind]]
    if len(outputs) != 1:
        report("GRAPH_OUTPUT_COUNT")
    for node in outputs:
        key = {"material": "Surface", "world": "Surface"}.get(kind)
        if key and not any(link.to_socket.identifier == key for link in incoming[node.name]):
            report("GRAPH_OPEN_OUTPUT", node, key)
    if cyclic(nodes, [link for link in links if not link.is_muted]):
        report("GRAPH_CYCLE")
    texture_bytes = 0
    visited_images = set()
    for node in nodes:
        node_type = node.bl_idname
        if not authoring_supported(node_type):
            report("GRAPH_FOREIGN_NODE", node)
        if node not in outputs and node_type not in {"NodeFrame", "NodeGroupInput"} and not outgoing[node.name]:
            report("GRAPH_ORPHAN", node)
        if node_type in COSTLY:
            report("COST_NODE", node)
        if node_type in EEVEE_ONLY and engine != "BLENDER_EEVEE":
            report("CONTEXT_ENGINE", node)
        if node_type == "ShaderNodeBsdfPrincipled":
            principled(node, report)
            if (socket_value(node, "Metallic", 0) >= 0.95 and socket_value(node, "Roughness", 1) <= 0.12
                    and dark_world(bpy.context.scene)):
                report("CONTEXT_METAL_WORLD", node)
            if kind == "material" and socket_value(node, "Alpha", 1) < 0.99 and owner.surface_render_method == "BLENDED":
                report("CONTEXT_TRANSPARENT_SORT", node, "Alpha")
            if socket_value(node, "Transmission Weight", 0) > 0.01 and socket_value(node, "Thin Wall", False):
                report("CONTEXT_THIN_WALL", node)
        if node_type in {"ShaderNodeUVMap", "ShaderNodeNormalMap"}:
            uv = node.uv_map
            if any(not obj.data.uv_layers or (uv and obj.data.uv_layers.get(uv) is None) for obj in consumers):
                report("TEXTURE_UV_MISSING", node)
        if node_type == "ShaderNodeBump" and any(link.from_node.bl_idname == "ShaderNodeNormalMap"
                                                  for link in incoming[node.name]):
            report("TEXTURE_DOUBLE_NORMAL", node)
        if node_type not in {"ShaderNodeTexImage", "ShaderNodeTexEnvironment"}:
            continue
        image = node.image
        if image is None:
            report("TEXTURE_IMAGE_MISSING", node)
            continue
        if image.name not in visited_images:
            visited_images.add(image.name)
            texture_bytes += image.size[0] * image.size[1] * max(image.channels, 1) * (4 if image.is_float else 1)
        if node_type == "ShaderNodeTexImage" and not incoming[node.name] and any(not obj.data.uv_layers for obj in consumers):
            report("TEXTURE_UV_MISSING", node)
        for link in outgoing[node.name]:
            field = link.to_socket.identifier
            normal = link.to_node.bl_idname == "ShaderNodeNormalMap"
            if field in COLOR_SOCKETS and not normal and image.colorspace_settings.name != "sRGB":
                report("TEXTURE_COLOR_SPACE", node, field)
            if (field in DATA_SOCKETS or normal) and image.colorspace_settings.name == "sRGB":
                report("TEXTURE_DATA_SPACE", node, field)
            if normal and image.get("bridge_image_role") != "normal":
                report("TEXTURE_NORMAL_CONVENTION", node, field)
    if kind == "material":
        usage = material_usage(bpy, owner)
        if usage["slots"] == 0:
            report("USAGE_UNUSED")
        if any(link.to_socket.identifier == "Displacement" and link.to_node in outputs for link in links):
            if owner.displacement_method == "BUMP":
                report("CONTEXT_DISPLACEMENT")
    else:
        usage = {"users": owner.users}
    if len(nodes) > 48:
        report("COST_GRAPH")
    if texture_bytes > 128 * 1024 * 1024:
        report("COST_TEXTURE_MEMORY")
    try:
        snapshot = snapshot_graph(tree, kind, material=owner if kind == "material" else None)
        revision = graph_revision(snapshot) if snapshot else None
    except BridgeError as error:
        if error.code == "GRAPH_CYCLE":
            report("GRAPH_GROUP_RECURSION")
        else:
            raise
    findings.sort(key=lambda item: (item["rule_id"], item.get("node", ""), item.get("socket", "")))
    limit = args.get("finding_limit", 32)
    return {"target_kind": kind, "target_name": owner.name, "graph_revision": revision, "rules_version": version,
            "graph": {"nodes": len(nodes), "links": len(links), "layers": sorted(Counter(node.bl_idname for node in nodes).items()),
                      "estimated_texture_bytes": texture_bytes}, "usage": usage,
            "finding_count": len(findings), "findings": findings[:limit]}


def analyze_material(args, _context):
    import bpy
    kind = args.get("target_kind", "material")
    collections = {"material": bpy.data.materials, "node_group": bpy.data.node_groups, "world": bpy.data.worlds}

    def describe(target_kind, owner):
        tree = owner if target_kind == "node_group" else owner.node_tree
        return analyze_tree(bpy, target_kind, owner, tree, args)

    if kind == "all":
        targets = [(key, owner) for key, items in collections.items() for owner in items
                   if key != "node_group" or owner.bl_idname == "ShaderNodeTree"]
        targets.sort(key=lambda pair: (pair[0], pair[1].name))
        start, limit = args.get("offset", 0), args.get("limit", 4)
        return {"total": len(targets), "items": [describe(*pair) for pair in targets[start:start + limit]]}
    name = args.get("target_name")
    owner = collections[kind].get(name) if name is not None else bpy.context.scene.world
    if owner is None or (kind == "node_group" and owner.bl_idname != "ShaderNodeTree"):
        fail("VALIDATION_ERROR", "Exact analysis target not found.")
    return describe(kind, owner)
