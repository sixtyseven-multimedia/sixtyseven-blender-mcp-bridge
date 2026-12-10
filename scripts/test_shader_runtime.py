"""Shader capability discovery runtime regression."""

import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.dispatcher import (
    dispatch, BridgeContext, OPERATIONS, is_mutating
)
from blender_chatgpt_bridge.protocol import BridgeError


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print("PASS:", label)


def call(operation, **args):
    return dispatch(operation, args, BridgeContext())


def collect(operation, **args):
    rows = []
    offset = 0

    while offset is not None:
        page = call(operation, offset=offset, limit=8, **args)
        assert page["offset"] == offset
        assert len(page["items"]) <= 8
        rows.extend(page["items"])

        next_offset = page["next_offset"]
        if next_offset is not None:
            assert next_offset > offset
        offset = next_offset

    assert len(rows) == page["total"]
    return rows


def snapshot(material):
    return (
        tuple((m.name, m.as_pointer()) for m in bpy.data.materials),
        tuple(
            (
                n.name, n.bl_idname, n.as_pointer(),
                tuple(
                    (
                        direction, s.identifier, s.enabled,
                        s.is_unavailable, s.is_linked,
                        repr(list(s.default_value))
                        if hasattr(
                            getattr(s, "default_value", None),
                            "__len__"
                        ) and not isinstance(s.default_value, str)
                        else repr(getattr(s, "default_value", None))
                    )
                    for direction, sockets in (
                        ("INPUT", n.inputs), ("OUTPUT", n.outputs)
                    )
                    for s in sockets
                )
            )
            for n in material.node_tree.nodes
        ),
        tuple(
            (
                l.from_node.name, l.from_socket.identifier,
                l.to_node.name, l.to_socket.identifier
            )
            for l in material.node_tree.links
        )
    )


def sockets(material, node):
    rows = collect(
        "get_shader_capabilities",
        material_name=material.name,
        node_name=node.name
    )
    assert len(rows) == len(node.inputs) + len(node.outputs)

    result = {
        (s["direction"], s["identifier"]): s
        for s in rows
    }
    assert len(result) == len(rows)
    return result


material = bpy.data.materials.new("BMB_RUNTIME")
material.use_nodes = True
tree = material.node_tree
tree.nodes.clear()

try:
    first = tree.nodes.new("ShaderNodeBsdfPrincipled")
    first.name = "Renamed Shader"

    second = tree.nodes.new("ShaderNodeBsdfPrincipled")
    second.name = "Second Shader"
    second.inputs["Roughness"].default_value = 0.125

    value = tree.nodes.new("ShaderNodeValue")
    rgb = tree.nodes.new("ShaderNodeRGB")
    noise = tree.nodes.new("ShaderNodeTexNoise")
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"

    baseline = snapshot(material)

    check(len(OPERATIONS) == 46, "operation count")
    for op in (
        "list_shader_capabilities",
        "get_shader_capabilities"
    ):
        check(not is_mutating(op), op + " read-only")

    catalog = collect("list_shader_capabilities")
    names = {x["node_type"] for x in catalog}

    check(len(names) == len(catalog), "unique catalog")
    check("ShaderNodeBsdfPrincipled" in names, "Principled registered")
    check("ShaderNode" not in names, "base excluded")
    check("ShaderNodeCustomGroup" not in names, "custom base excluded")

    rows = sockets(material, first)
    rough = rows[("INPUT", "Roughness")]

    check(rough["write_eligible"], "eligible roughness")
    check(rough["value_type"] == "FLOAT", "float")
    check(rough["value"] == first.inputs["Roughness"].default_value, "exact value")
    check(rough["constraints"]["hard_min"] == 0, "hard minimum")
    check(rough["constraints"]["hard_max"] == 1, "hard maximum")

    check(
        sockets(material, second)[("INPUT", "Roughness")]["value"] == 0.125,
        "individual renamed node address"
    )

    color = rows[("INPUT", "Base Color")]
    check(color["value_type"] == "COLOR", "color")
    check(len(color["value"]) == 4, "RGBA dimensions")
    check(
        color["constraints"]["hard_max"] >
        color["constraints"]["soft_max"],
        "hard and soft bounds differ"
    )

    check(rows[("INPUT", "Normal")]["value_type"] == "VECTOR", "vector")

    check(
        sockets(material, value)[("OUTPUT", "Value")]["write_eligible"],
        "value source eligible"
    )
    check(
        sockets(material, rgb)[("OUTPUT", "Color")]["write_eligible"],
        "RGB source eligible"
    )
    check(
        not sockets(material, noise)[("OUTPUT", "Fac")]["write_supported"],
        "computed output unsupported"
    )

    rows = sockets(material, mix)
    check(rows[("INPUT", "A_Color")]["write_eligible"], "active color")
    check(not rows[("INPUT", "A_Float")]["write_eligible"], "inactive float")

    check(snapshot(material) == baseline, "independent read-only snapshot")

    mix.data_type = "FLOAT"
    rows = sockets(material, mix)
    check(rows[("INPUT", "A_Float")]["write_eligible"], "dynamic float activated")
    check(not rows[("INPUT", "A_Color")]["write_eligible"], "dynamic color disabled")
    mix.data_type = "RGBA"

    link = tree.links.new(value.outputs[0], first.inputs["Roughness"])
    try:
        row = sockets(material, first)[("INPUT", "Roughness")]
        check(row["linked"] and not row["write_eligible"], "linked input blocked")
    finally:
        tree.links.remove(link)

    check(
        sockets(material, first)[("INPUT", "Roughness")]["write_eligible"],
        "unlinked input restored"
    )

    for bad in (
        {"node_name": "DOES_NOT_EXIST"},
        {"node_name": first.name, "limit": 17},
        {"node_name": first.name, "value": 1}
    ):
        try:
            call("get_shader_capabilities", material_name=material.name, **bad)
        except BridgeError:
            print("PASS: invalid request rejected")
        else:
            raise AssertionError("Invalid request accepted")

    with tempfile.TemporaryDirectory(prefix="bmb_shader_") as tmp:
        path = str(Path(tmp) / "library.blend")
        bpy.data.libraries.write(path, {material})

        with bpy.data.libraries.load(path, link=True) as (source, target):
            target.materials = [material.name]

        linked = target.materials[0]
        library = linked.library

        try:
            check(library is not None, "library linked")
            check(not linked.is_editable, "library not editable")

            matches = [
                m for m in bpy.data.materials
                if m.name == material.name
            ]

            check(len(matches) == 2, "ambiguous material fixture")

            for operation, extra in (
                ("get_material", {}),
                ("get_material_graph", {"domain": "nodes"}),
                ("get_shader_capabilities", {"node_name": first.name}),
            ):
                try:
                    call(
                        operation,
                        material_name=material.name,
                        **extra
                    )
                except BridgeError as exc:
                    check(
                        "Ambiguous material name:" in str(exc),
                        operation + " rejects ambiguous material"
                    )
                else:
                    raise AssertionError(
                        operation + " accepted ambiguous material"
                    )

            node = linked.node_tree.nodes.get(first.name)
            from blender_chatgpt_bridge.shader_capabilities import inspect_node

            row = next(
                s for s in inspect_node(linked, node)
                if s["direction"] == "INPUT"
                and s["identifier"] == "Roughness"
            )

            check(row["readable"], "library readable")
            check(row["write_supported"], "library support retained")
            check(not row["write_eligible"], "library blocked")
            check(
                row["blocked_reason"] == "MATERIAL_NOT_EDITABLE",
                "library blocking reason"
            )
        finally:
            bpy.data.materials.remove(linked)
            bpy.data.libraries.remove(library)

    check(
        sockets(material, first)[("INPUT", "Roughness")]["write_eligible"],
        "unique material address restored"
    )

    check(snapshot(material) == baseline, "original state restored")

finally:
    bpy.data.materials.remove(material)

print("PASS: SHADER CAPABILITY RUNTIME REGRESSION")
