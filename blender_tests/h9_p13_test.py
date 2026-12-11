"""Build the combined H9 P-13 calibration scene from factory startup."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

import bpy
from mathutils import Vector

assert bpy.app.background and not bpy.data.filepath
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations.graph_editing import BlenderGraph
from blender_chatgpt_bridge.graph_codec import graph_revision
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision, object_revision, tag_revision

SESSION = str(uuid4())
SCENE = bpy.context.scene
CONTEXT = BridgeContext()
EVIDENCE = ROOT / "docs" / "evidence" / "h9" / "P-13"


def call(operation, **args):
    return dispatch(operation, args, CONTEXT)


def write(operation, **args):
    return call(operation, operation_id=uuid4().hex, expected_session_id=SESSION, **args)


def setup_material(key, name, params=None):
    fields = {"params": json.dumps(params)} if params is not None else {}
    return write("material_library", action="instantiate", definition_name=key, material_name=name, **fields)


def mesh_ref(obj):
    return {"name": obj.name, "expected_object_revision": object_revision(obj)}


def add_slot(obj, material):
    previous = call("manage_material_slots", action="list", object_name=obj.name)
    return write("manage_material_slots", action="add_slot", object_name=obj.name,
                 expected_slots_revision=previous["slots_revision"], material_name=material)


def assign_zones(obj, zones):
    for index, (tag, indices) in enumerate(zones.items()):
        selection = {"domain": "faces", "criteria": [{"by": "indices", "indices": indices}]}
        write("tag_elements", name=obj.name, selection=selection, tag=tag, tag_action="set",
              expected_mesh_revision=mesh_revision(obj.data), expected_tag_revision=tag_revision(obj.data))
        old = call("manage_material_slots", action="list", object_name=obj.name)
        write("manage_material_slots", action="assign_faces", object_name=obj.name, slot_index=index, face_tag=tag,
              expected_slots_revision=old["slots_revision"], expected_mesh_revision=old["mesh_revision"],
              expected_tag_revision=old["tag_revision"])


def fixture_box(name, location, scale, material=None):
    bpy.ops.mesh.primitive_cube_add(size=2, location=location)
    obj = bpy.context.object
    obj.name = name
    for vertex in obj.data.vertices:
        for i in range(3):
            vertex.co[i] *= scale[i]
    obj.data.update()
    if material:
        add_slot(obj, material)
    return obj


def build():
    setup_material("paint_metallic_clearcoat", "P13 Lacquer")
    setup_material("metal_polished", "P13 Chrome")
    setup_material("rubber", "P13 Insert")
    setup_material("glass_clear", "P13 Glass")
    setup_material("glass_clear", "P13 Thin Glass")
    setup_material("emissive_panel", "P13 Emission")
    setup_material("rubber", "P13 Remap Source")
    source = SCENE.objects["Cube"]
    source.name = "P13 Housing Stock"
    for vertex in source.data.vertices:
        vertex.co.x *= 2.45
        vertex.co.y *= 0.62
        vertex.co.z *= 1.32
    source.data.update()
    write("mesh_bevel", name=source.name, new_name="P13 Housing", width=0.16, segments=3,
          expected_mesh_revision=mesh_revision(source.data),
          selection={"domain": "edges", "criteria": [{"by": "everything"}]},
          retire_source=True)
    housing = SCENE.objects["P13 Housing"]
    housing.data.materials.clear()
    for material in ("P13 Lacquer", "P13 Chrome", "P13 Remap Source"):
        add_slot(housing, material)
    insert = fixture_box("P13 Insert Frame", (0,-0.73,0.13), (1.66,0.16,0.88), "P13 Remap Source")
    for layer in list(insert.data.uv_layers):
        insert.data.uv_layers.remove(layer)
    for layer in housing.data.uv_layers:
        insert.data.uv_layers.new(name=layer.name, do_init=False)
    bpy.context.view_layer.update()
    joined = write("organize_objects", action={"type":"join","sources":[mesh_ref(housing),mesh_ref(insert)],
                   "new_name":"P13 Assembly","retire_source":True})
    combined = SCENE.objects[joined["name"]]
    zones = {"housing": [], "chrome": [], "insert": []}
    for poly in combined.data.polygons:
        key = "insert" if poly.center.y < -0.65 else ("chrome" if -0.96 < poly.normal.y < -0.3 else "housing")
        zones[key].append(poly.index)
    assert all(zones.values()), zones
    assign_zones(combined, zones)
    uv = call("manage_uv", action="list_layers", object_name=combined.name)
    write("manage_uv", action="add_layer", object_name=combined.name, layer="P13 Panel", expected_mesh_revision=uv["mesh_revision"])
    uv = call("manage_uv", action="list_layers", object_name=combined.name)
    write("manage_uv", action="project", object_name=combined.name, layer="P13 Panel", method="planar", axis="y",
          scale=[0.35,0.18], offset_uv=[0.5,0.5], face_tag="insert", expected_mesh_revision=uv["mesh_revision"],
          expected_tag_revision=uv["tag_revision"])
    state = call("manage_material_slots", action="list", object_name=combined.name)
    state = write("manage_material_slots", action="remap", material_name="P13 Remap Source", replacement_material_name="P13 Insert",
                  targets=[{"object_name":combined.name,"expected_slots_revision":state["slots_revision"]}])["objects"][0]
    assert sum(slot["face_count"] for slot in state["slots"] if slot["material_name"]) == len(combined.data.polygons)
    assert all(any(slot["face_count"] > 0 and slot["material_name"] == name for slot in state["slots"])
               for name in ("P13 Lacquer", "P13 Chrome", "P13 Insert"))
    fixture_box("P13 Volume Glass", (-0.62,-0.94,0.18), (0.82,0.16,0.60), "P13 Glass")
    fixture_box("P13 Thin Glass", (0.83,-0.9,0.18), (0.46,0.025,0.60), "P13 Thin Glass")
    fixture_box("P13 Separate Emitter", (0,-0.92,-0.72), (1.15,0.045,0.052), "P13 Emission")
    return state


def patch_material(material, ops):
    owner = bpy.data.materials[material]
    before = graph_revision(BlenderGraph(bpy, owner, "material", owner.node_tree.name).snapshot())
    return write("edit_material_graph", target_kind="material", target_name=material,
                 expected_revision=before, ops=ops)


def render_views(*, setup_only=False):
    glass = bpy.data.materials["P13 Thin Glass"]
    node = glass.node_tree.nodes["Principled BSDF"]
    if node.inputs.get("Thin Wall") is not None:
        patch_material(glass.name, [{"op":"set_values","node":node.name,
                                     "values":[{"socket":"Thin Wall","boolean":True}]}])
    patch_material("P13 Glass", [
        {"op":"add_node","node":"Volume Tint","type":"ShaderNodeVolumeAbsorption",
         "values":[{"socket":"Color","color":[0.18,0.38,0.46,1]},{"socket":"Density","number":0.16}]},
        {"op":"link","from_node":"Volume Tint","from_socket":"Volume","to_node":"Material Output","to_socket":"Volume"}])
    world = SCENE.world
    before = graph_revision(BlenderGraph(bpy, world, "world", world.node_tree.name).snapshot())
    write("edit_material_graph", target_kind="world", target_name=world.name, expected_revision=before,
          ops=[{"op":"set_values","node":"Background","values":[{"socket":"Color","color":[0.2,0.22,0.24,1]}]}])
    render = call("configure_render", action="get")
    write("configure_render", action="set", expected_revision=render["render_revision"],
          engine="CYCLES", view_transform="AgX", exposure=0.25, cycles_max_bounces=8)
    SCENE.render.threads_mode = "FIXED"
    SCENE.render.threads = 4
    for obj in list(SCENE.objects):
        if obj.type == "LIGHT":
            obj.hide_render = True
    for name, pos, power, size in [
        ("Key",(-4,-5,6),650,5), ("Fill",(4,-3,3),375,4), ("Rim",(0,3,5),550,4),
    ]:
        lamp = bpy.data.lights.new("P13 "+name,"AREA")
        lamp.energy, lamp.shape, lamp.size = power,"DISK",size
        obj = bpy.data.objects.new(lamp.name,lamp)
        SCENE.collection.objects.link(obj)
        obj.location = pos
        obj.rotation_euler = (-Vector(pos)).to_track_quat("-Z","Y").to_euler()
    camera = SCENE.camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 6.7
    if setup_only:
        return
    evidence = []
    for label, pos in [("front",(0,-11,0.25)), ("right",(6,-10,3.8)), ("left",(-6.5,-9,4.2))]:
        camera.location = pos
        camera.rotation_euler = (-Vector(pos)).to_track_quat("-Z","Y").to_euler()
        out = call("render_preview", width=640,height=380,samples=20,format="png",camera_name=camera.name)
        payload = base64.b64decode(out["image_base64"])
        assert payload.startswith(b"\x89PNG")
        filename = f"scene-{label}.png"
        (EVIDENCE/filename).write_bytes(payload)
        evidence.append({"file":filename,"camera_position":list(pos),"sha256":hashlib.sha256(payload).hexdigest(),
                         "width":out["width"],"height":out["height"]})
    return evidence


def emission_comparison():
    from bpy_extras.object_utils import world_to_camera_view
    import numpy as np

    camera = SCENE.camera
    camera.location = (0, -11, 0.25)
    camera.rotation_euler = (-camera.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    emitter = SCENE.objects["P13 Separate Emitter"]
    origin = world_to_camera_view(SCENE, camera, emitter.location)
    width, height = 320, 190
    x, y = round(origin.x * width), round(origin.y * height)
    material = bpy.data.materials["P13 Emission"]
    node = material.node_tree.nodes["Principled BSDF"]
    strength = node.inputs["Emission Strength"].default_value

    def capture(label):
        rendered = call("render_preview", width=width,height=height,samples=12,format="png",camera_name=camera.name)
        file = EVIDENCE / ("emission-" + label + ".png")
        file.write_bytes(base64.b64decode(rendered["image_base64"]))
        image = bpy.data.images.load(str(file), check_existing=False)
        try:
            pixels = np.empty(width * height * 4, dtype=np.float32)
            image.pixels.foreach_get(pixels)
            rgb = pixels.reshape(height, width, 4)[:, :, :3]
            lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
            return {"emitter": float(lum[y-1:y+2,x-34:x+34].mean()),
                    "neighbor": float(lum[y+6:y+10,x+38:x+46].mean())}
        finally:
            bpy.data.images.remove(image)

    active = capture("on")
    patch_material(material.name,[{"op":"set_values","node":node.name,
                                   "values":[{"socket":"Emission Strength","number":0}]}])
    try:
        inactive = capture("off")
    finally:
        patch_material(material.name,[{"op":"set_values","node":node.name,
                                       "values":[{"socket":"Emission Strength","number":strength}]}])
    assert active["emitter"] - inactive["emitter"] > 0.15, (active, inactive)
    assert abs(active["neighbor"] - inactive["neighbor"]) < 0.10, (active, inactive)
    return {"on":active,"off":inactive,"neighbor_abs_delta":abs(active["neighbor"]-inactive["neighbor"])}


def emission_scatter_followup():
    from bpy_extras.object_utils import world_to_camera_view
    import numpy as np

    camera = SCENE.camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 6.7
    camera.location = (0, -11, 0.25)
    camera.rotation_euler = (-camera.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    width, height = 320, 190
    emitter = SCENE.objects["P13 Separate Emitter"]
    origin = world_to_camera_view(SCENE, camera, emitter.location)
    x, y = round(origin.x * width), round(origin.y * height)
    masks = {"emitter": [x-34, y-1, x+34, y+2], "adjacent": [x+38, y+6, x+46, y+10],
             "distant_control": [x-88, y+36, x-70, y+48]}
    material = bpy.data.materials["P13 Emission"]
    node = material.node_tree.nodes["Principled BSDF"]
    strength = node.inputs["Emission Strength"].default_value
    before_seed = SCENE.cycles.seed
    SCENE.render.threads_mode = "FIXED"
    SCENE.render.threads = 2
    report = {"masks_xyxy_bottom_left": masks, "width": width, "height": height,
              "samples": 24, "luminance_basis": "decoded preview RGB weighted 0.2126/0.7152/0.0722",
              "emission_strength_on": strength, "emission_strength_off": 0, "pairs": []}

    def strength_to(value):
        patch_material(material.name,[{"op":"set_values","node":node.name,
                                       "values":[{"socket":"Emission Strength","number":value}]}])

    def capture(seed, state):
        result = call("render_preview", width=width,height=height,samples=24,format="png",camera_name=camera.name)
        file = EVIDENCE / f"r4-seed-{seed}-{state}.png"
        payload = base64.b64decode(result["image_base64"])
        file.write_bytes(payload)
        image = bpy.data.images.load(str(file), check_existing=False)
        try:
            rgba = np.empty(width*height*4,dtype=np.float32)
            image.pixels.foreach_get(rgba)
            lum = rgba.reshape(height,width,4)[:,:,:3] @ np.array([.2126,.7152,.0722])
            values = {label: float(lum[y0:y1,x0:x1].mean()) for label,(x0,y0,x1,y1) in masks.items()}
        finally:
            bpy.data.images.remove(image)
        return {"image": file.name, "sha256": hashlib.sha256(payload).hexdigest(), "measurements": values}

    try:
        for seed in (17, 47):
            SCENE.cycles.seed = seed
            strength_to(0)
            off = capture(seed, "off")
            strength_to(strength)
            on = capture(seed, "on")
            report["pairs"].append({"seed": seed, "off": off, "on": on,
                "delta": {k:on["measurements"][k]-off["measurements"][k] for k in masks}})
    finally:
        strength_to(strength)
        SCENE.cycles.seed = before_seed
    (EVIDENCE/"r4-emission.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")


def main():
    EVIDENCE.mkdir(exist_ok=True)
    state = build()
    owner = bpy.data.materials["P13 Lacquer"]
    graph = BlenderGraph(bpy, owner, "material", owner.node_tree.name)
    before = graph_revision(graph.snapshot())
    try:
        patch_material(owner.name, [
            {"op":"set_values","node":"Principled BSDF","values":[{"socket":"Roughness","number":0.86}]},
            {"op":"link","from_node":"Principled BSDF","from_socket":"NoSuchSocket",
             "to_node":"Material Output","to_socket":"Surface"}])
    except BridgeError as error:
        assert error.code == "SOCKET_NOT_FOUND", (error.code, error.details)
    else:
        raise AssertionError("Invalid patch unexpectedly succeeded")
    assert graph_revision(graph.snapshot()) == before
    images = render_views()
    emission = emission_comparison()
    materials = {slot["material_name"] for slot in state["slots"] if slot["material_name"]}
    materials.update({"P13 Glass", "P13 Thin Glass", "P13 Emission"})
    analyses = [call("analyze_material", target_name=name, finding_limit=64) for name in sorted(materials)]
    assert not any(item["severity"] == "error" for analysis in analyses for item in analysis["findings"])
    report = {"assembly": state, "material_analysis": analyses, "failed_patch_revision": before, "images": images, "emission": emission}
    (EVIDENCE/"scene-report.json").write_text(json.dumps(report,indent=2)+"\n", encoding="utf-8")
    print("PASS: P-13 all faces assigned, three material zones, remap, UV, rollback, analysis and three scene views")


with tempfile.TemporaryDirectory() as work:
    CONTEXT.temp_dir = work
    if "--r4-only" in sys.argv:
        EVIDENCE.mkdir(exist_ok=True)
        build()
        render_views(setup_only=True)
        emission_scatter_followup()
    else:
        main()
