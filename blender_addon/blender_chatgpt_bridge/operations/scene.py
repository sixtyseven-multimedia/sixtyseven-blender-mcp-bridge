from __future__ import annotations

from typing import Any

from ..protocol import BridgeError


def _bpy() -> Any:
    import bpy

    return bpy


def set_world(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    bpy = _bpy()
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    world = scene.world
    # Default node names are translated and may also refer to disconnected nodes.
    target = {"CYCLES": "CYCLES", "BLENDER_EEVEE": "EEVEE"}.get(scene.render.engine, "ALL")
    output = world.node_tree.get_output_node(target) if world.node_tree else None
    links = output.inputs["Surface"].links if output else ()
    background = links[0].from_node if len(links) == 1 else None
    if (background is None or background.bl_idname != "ShaderNodeBackground"
            or background.mute or links[0].is_muted):
        raise BridgeError("VALIDATION_ERROR", "World Surface requires a directly connected Background shader.")
    for field, socket in (("color", "Color"), ("strength", "Strength")):
        if field in args and background.inputs[socket].is_linked:
            raise BridgeError("VALIDATION_ERROR", f"World Background {socket} is driven by a link.")
    if "color" in args:
        world.color = args["color"]
        background.inputs["Color"].default_value = [*args["color"], 1.0]
    strength = args.get("strength")
    if strength is not None:
        background.inputs["Strength"].default_value = strength
    return {
        "world_name": world.name,
        "color": list(world.color),
        "strength": strength,
    }
