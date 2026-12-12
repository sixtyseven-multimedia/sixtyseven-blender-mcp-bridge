"""Verify set_world on real translated factory nodes in an isolated Blender process."""
import sys
from pathlib import Path

import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError


def update(**args):
    return dispatch("set_world", args, BridgeContext())


def reject(**args):
    try:
        update(**args)
    except BridgeError as error:
        assert error.code == "VALIDATION_ERROR", error
    else:
        raise AssertionError("Unexpected success on unsupported world graph")


prefs = bpy.context.preferences.view
scene = bpy.context.scene
for language, translate, expected in (("de_DE", True, "Hintergrund"),
                                      ("de_DE", False, "Background"),
                                      ("en_US", True, "Background")):
    prefs.language = language
    prefs.use_translate_new_dataname = translate
    scene.render.engine = "CYCLES" if not translate else "BLENDER_EEVEE"
    scene.world = None
    rgb = [0.125, 0.25, 0.5]
    update(color=rgb, strength=2.5)
    world = scene.world
    tree = world.node_tree
    bg = tree.nodes[expected]
    assert list(bg.inputs["Color"].default_value) == rgb + [1.0]
    assert bg.inputs["Strength"].default_value == 2.5
    bg.name = "Custom"
    decoy = tree.nodes.new("ShaderNodeBackground")
    decoy.name = "Background"
    decoy.inputs["Strength"].default_value = 7
    update(strength=0)
    assert bg.inputs["Strength"].default_value == 0
    assert decoy.inputs["Strength"].default_value == 7
    assert list(world.color) == rgb
    update(color=[0.5, 0.25, 0.125])
    assert list(bg.inputs["Color"].default_value) == [0.5, 0.25, 0.125, 1.0]
    assert bg.inputs["Strength"].default_value == 0
    rgb = list(world.color)
    tree.links.new(tree.nodes.new("ShaderNodeTexSky").outputs[0], bg.inputs["Color"])
    reject(color=[1, 1, 1], strength=8)
    assert list(world.color) == rgb and bg.inputs["Strength"].default_value == 0
    update(strength=3)
    assert bg.inputs["Strength"].default_value == 3
    tree.nodes.remove(bg)
    reject(strength=9)
    assert decoy.inputs["Strength"].default_value == 7
    print("PASS", language, translate, expected)
