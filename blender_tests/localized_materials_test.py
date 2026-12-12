"""Exercise translated factory nodes and literal user names in isolated Blender."""
import json
import sys
from pathlib import Path
from uuid import uuid4

import bpy

assert bpy.app.background and not bpy.data.filepath
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations.preview_stats import neutral
from blender_chatgpt_bridge.protocol import BridgeError


def call(op, action, **args):
    if action in {"instantiate", "shaper_create"}:
        args.update(operation_id=uuid4().hex, expected_session_id=session)
    return dispatch(op, {"action": action, **args}, context)


def library(action, **args):
    return call("material_library", action, **args)


def check_existing(target, payload):
    tree = target.node_tree
    before = {node.name: node.as_pointer() for node in tree.nodes}
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 0.875
    revision = library("export", material_name=target.name)["graph_revision"]
    library("instantiate", definition=payload, material_name=target.name,
            if_exists="update", expected_revision=revision)
    assert {node.name: node.as_pointer() for node in tree.nodes} == before, list(tree.nodes.keys())
    assert len(tree.nodes) == 2 and len(tree.links) == 1
    assert tree.links[0].from_node == shader and tree.links[0].to_node.is_active_output
    assert shader.inputs["Roughness"].default_value == 0.375


def check_language(lang):
    prefs.language = lang
    prefs.use_translate_new_dataname = True
    assert bpy.app.translations.locale == lang, bpy.app.translations.locale
    key = "metal_polished"
    for item in library("list")["definitions"]:
        assert library("validate", definition_name=item["name"])["valid"]
    source = bpy.data.materials.new("Native")
    nodes = source.node_tree.nodes
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    if lang != "en_US":
        assert output.name != "Material Output"
    if lang in {"fr_FR", "es", "ja_JP"}:
        assert shader.name != "Principled BSDF"
    shader.inputs["Roughness"].default_value = 0.375
    native = library("export", material_name=source.name)
    assert not native["unsupported"], native["unsupported"]
    payload = json.dumps(native["definition"])
    check_existing(source, payload)
    if lang == "de_DE":
        legacy = json.loads(payload.replace('"Material Output"', '"Material-Ausgabe"'))
        legacy["graph"]["ops"].insert(0, {"op": "remove_node", "node": "Material Output"})
        check_existing(source, json.dumps(legacy))
    if lang == "fr_FR":
        extra = nodes.new("ShaderNodeBsdfPrincipled")
        before = library("export", material_name=source.name)["graph_revision"]
        try:
            library("instantiate", definition=payload, material_name=source.name,
                    if_exists="update", expected_revision=before)
        except BridgeError as error:
            assert error.code == "DEFINITION_INVALID", error
        else:
            raise AssertionError("Ambiguous target was accepted")
        assert library("export", material_name=source.name)["graph_revision"] == before
        nodes.remove(extra)
    for locale in languages:
        prefs.language = locale
        other = bpy.data.materials.new("Other")
        check_existing(other, payload)
        bpy.data.materials.remove(other)
    prefs.language = lang
    revision = library("export", material_name=source.name)["graph_revision"]
    library("instantiate", definition=json.dumps(native["definition"]), material_name="Copy " + lang)
    copy = bpy.data.materials["Copy " + lang]
    assert sorted(n.type for n in copy.node_tree.nodes) == ["BSDF_PRINCIPLED", "OUTPUT_MATERIAL"]
    assert len(copy.node_tree.links) == 1
    original_names = list(nodes.keys())
    library("instantiate", definition_name=key, material_name=source.name,
            if_exists="update", expected_revision=revision)
    assert list(nodes.keys()) == original_names
    assert library("export", material_name=source.name)["graph_revision"] != revision
    bpy.data.materials.remove(source)
    result = library("instantiate", definition_name=key, material_name=lang)
    exported = library("export", material_name=lang)
    assert not exported["unsupported"], exported["unsupported"]
    definition = exported["definition"]
    payload = json.dumps(definition)
    assert library("validate", definition=payload)["valid"]
    bpy.data.materials.remove(bpy.data.materials[lang])
    restored = library("instantiate", definition=payload, material_name=lang)
    assert restored["graph_revision"] == result["graph_revision"]
    settings = dict(definition, graph={"ops": []}, settings={"viewport_color": [0.125, 0.25, 0.5, 1]})
    assert library("validate", definition=json.dumps(settings))["valid"]
    library("instantiate", definition=json.dumps(settings), material_name="Settings " + lang)
    assert list(bpy.data.materials["Settings " + lang].diffuse_color) == settings["settings"]["viewport_color"]

    # A generated surface edit and a literal user edit must address different nodes.
    nodes = bpy.data.materials[lang].node_tree.nodes
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    shader.name = "My shader"
    literal = nodes.new("ShaderNodeValue")
    literal.name = "Principled BSDF"
    revision = library("export", material_name=lang)["graph_revision"]
    edit = dict(settings, surface={"specular_roughness": 0.375},
                graph={"ops": [{"op": "set_node", "node": literal.name, "label": "literal"}]})
    library("instantiate", definition=json.dumps(edit), material_name=lang,
            if_exists="update", expected_revision=revision)
    assert literal.label == "literal" and shader.inputs["Roughness"].default_value == 0.375
    assert shader.name == "My shader" and literal.name == "Principled BSDF"
    named = library("export", material_name=lang)
    assert not named["unsupported"], named["unsupported"]
    library("instantiate", definition=json.dumps(named["definition"]), material_name="Named " + lang)
    named_nodes = bpy.data.materials["Named " + lang].node_tree.nodes
    assert named_nodes["Principled BSDF"].type == "VALUE"
    assert named_nodes["My shader"].type == "BSDF_PRINCIPLED"

    layer = bpy.context.view_layer
    old = layer.material_override
    count = len(bpy.data.materials)
    with neutral(bpy):
        bsdf = next(n for n in layer.material_override.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        assert abs(bsdf.inputs["Roughness"].default_value - 0.8) < 1e-5
    assert layer.material_override == old and len(bpy.data.materials) == count
    for kind in ("gobo_flag", "softbox_panel"):
        revision = call("manage_lighting", "get")["revision"]
        name = kind + lang
        call("manage_lighting", "shaper_create", expected_revision=revision, name=name, kind=kind)
        mat = bpy.data.objects[name].data.materials[0]
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        assert bsdf.inputs["Roughness"].default_value == 1
        if kind == "gobo_flag":
            assert bsdf.inputs["Base Color"].default_value[0] == 0
        else:
            assert bsdf.inputs["Emission Strength"].default_value == 1
    print("PASS", lang)
    return payload, result["graph_revision"]


context = BridgeContext()
session = str(uuid4())
prefs = bpy.context.preferences.view
languages = ("en_US", "de_DE", "fr_FR", "es", "ja_JP")
for lang in languages:
    payload, revision = check_language(lang)
    bpy.data.materials.remove(bpy.data.materials[lang])
    prefs.language = "de_DE" if lang == "en_US" else "en_US"
    restored = library("instantiate", definition=payload, material_name=lang)
    assert restored["graph_revision"] == revision
    print("PASS cross-language", lang, prefs.language)
