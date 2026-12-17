"""Inspect and append end to end, through the real command queue (protocol 1.9.0).

Runs headless (``blender -b --factory-startup --python``). Source and target
files are created in a throwaway project folder under the system temp
directory. The source file's hash is checked before and after every call.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path
from uuid import uuid4

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge import bridge_server  # noqa: E402
from blender_chatgpt_bridge.operations import append as append_module  # noqa: E402

RESULT = os.environ.get("APPEND_RESULT")
checks: list[str] = []
scratch = Path(tempfile.mkdtemp(prefix="bridge-append-test-"))
root = scratch / "project"
SOURCE = "assets/source.blend"


def ok(condition, label, detail=None):
    if not condition:
        raise AssertionError(f"{label}: {detail!r}")
    checks.append(label)


def controller():
    return bridge_server._controller


def call(operation, args=None, *, bind=False, op_id=None):
    args = dict(args or {})
    if bind:
        args["operation_id"] = op_id or uuid4().hex[:16]
        args["expected_session_id"] = controller().queue.session_id
    job = controller().queue.submit(str(uuid4()), operation, args, bridge_server.is_mutating(operation),
                                    operation_id=args.get("operation_id"),
                                    expected_session_id=args.get("expected_session_id"))
    controller().execute_pending()
    assert job.event.is_set(), operation
    return job.response


def result(response):
    assert response["ok"], response
    return response["result"]


def error(response):
    assert not response["ok"], response
    return response["error"]["code"], response["error"].get("details") or {}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inventory():
    return append_module._inventory()


def material(name, roughness):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = roughness
    return mat


def mesh_object(name, collection, verts=None):
    mesh = bpy.data.meshes.new(name + "Mesh")
    verts = verts or [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    mesh.from_pydata(verts, [], [tuple(range(len(verts)))])
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def build_source():
    bpy.ops.wm.read_homefile(use_empty=True, load_ui=False)
    scene = bpy.context.scene
    scene.name = "Scene"
    top = scene.collection
    props = bpy.data.collections.new("Props")
    props.hide_render = True
    inner = bpy.data.collections.new("Inner")
    deep = bpy.data.collections.new("Deep")
    deep.hide_viewport = True
    top.children.link(props)
    props.children.link(inner)
    inner.children.link(deep)
    box = mesh_object("Box", props)
    inner.objects.link(box)  # Two memberships.
    box.data.materials.append(material("Velvet", 0.5))
    ball = mesh_object("Ball", deep)
    kept = material("Kept", 0.2)
    kept.use_fake_user = True
    ball.data.materials.append(kept)

    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("CamData"))
    top.objects.link(cam)
    lamp = bpy.data.objects.new("Lamp", bpy.data.lights.new("LampData", "POINT"))
    top.objects.link(lamp)
    rig = bpy.data.objects.new("Rig", None)
    top.objects.link(rig)
    rig.location = (1, 2, 3)
    rig.keyframe_insert("location", frame=1)
    cloth = mesh_object("Cloth", top, [(x, y, 0) for x in range(4) for y in range(4)][:4])
    cloth.data.materials.append(material("Satin", 0.3))
    hem = mesh_object("Hem", top)
    deform = hem.modifiers.new("SD", "SURFACE_DEFORM")
    deform.target = cloth
    bound = False
    try:
        with bpy.context.temp_override(object=hem, active_object=hem):
            bpy.ops.object.surfacedeform_bind(modifier="SD")
        bound = deform.is_bound
    except RuntimeError:
        pass
    cord = mesh_object("Cord", top)
    cord.parent = hem
    constraint = cord.constraints.new("COPY_LOCATION")
    constraint.target = rig
    curve = cord.driver_add("location", 2)
    variable = curve.driver.variables.new()
    variable.targets[0].id = lamp
    variable.targets[0].data_path = "location.x"
    curve.driver.expression = "var"
    python = cord.driver_add("location", 1)
    python.driver.expression = "sum([frame])"
    pivot = bpy.data.objects.new("Pivot", None)
    top.objects.link(pivot)
    arm = mesh_object("Arm", top)
    arm.parent = pivot
    library = bpy.data.collections.new("Library Props")
    mesh_object("Lib Mesh", library)
    instance = bpy.data.objects.new("Inst", None)
    instance.instance_type = "COLLECTION"
    instance.instance_collection = library
    top.objects.link(instance)
    big = bpy.data.collections.new("Big")
    bpy.data.scenes.new("Heavy").collection.children.link(big)
    heavy = mesh_object("Heavy", big)
    heavy.modifiers.new("Sub", "SUBSURF").levels = 4
    (root / "assets").mkdir(parents=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(root / SOURCE))
    return bound


def build_target():
    bpy.ops.wm.read_homefile(use_empty=True, load_ui=False)
    mesh_object("Box", bpy.context.scene.collection)  # Forces a rename.
    holder = mesh_object("Holder", bpy.context.scene.collection)
    holder.data.materials.append(material("Satin Copy", 0.3))  # Identical to Satin.
    holder.data.materials.append(material("Velvet", 0.8))  # Same name, different value.
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "target.blend"))
    # A source that links another file.
    bpy.ops.wm.read_homefile(use_empty=True, load_ui=False)
    with bpy.data.libraries.load(str(root / SOURCE), link=True) as (_available, linked):
        linked.objects = ["Box"]
    bpy.context.scene.collection.objects.link(linked.objects[0])
    holder = bpy.data.objects.new("Linked Holder", None)
    bpy.context.scene.collection.objects.link(holder)
    holder.parent = linked.objects[0]
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "assets" / "linking.blend"))
    bpy.ops.wm.open_mainfile(filepath=str(root / "target.blend"), load_ui=False)


def test_inspect(source_hash):
    listing = result(call("inspect_blend", {"relative_path": SOURCE, "kind": "objects", "limit": 5}))
    ok(listing["total"] == 13 and listing["names"] == sorted(listing["names"]) and listing["truncated"]
       and listing["next_offset"] == 5, "inspect lists object names with paging", listing)
    ok(len(bpy.data.libraries) == 0, "listing leaves no library entry")
    scenes = result(call("inspect_blend", {"relative_path": SOURCE, "kind": "scenes"}))
    ok(scenes["names"] == ["Heavy", "Scene"], "inspect lists scenes", scenes)
    detail = result(call("inspect_blend", {"relative_path": SOURCE, "detail": {"kind": "scene", "name": "Scene"}}))
    tree = detail["trees"][0]["tree"]
    props = tree["children"][0]
    ok(props["name"] == "Props" and props["flags"]["hide_render"] and "Box" in props["objects"]
       and props["children"][0]["name"] == "Inner" and "Box" in props["children"][0]["objects"]
       and props["children"][0]["children"][0]["flags"]["hide_viewport"], "detail reports the collection tree [E1]", tree)
    ok(detail["warnings"]["python_drivers"] >= 1, "detail reports python drivers", detail["warnings"])
    ok("Library Props" in detail["instanced_collections"], "detail reports instanced collections", detail)
    ok(detail["resources"]["base"]["vertices"] > 0 and detail["budget"]["exceeded"] == [],
       "detail reports a resource estimate within budget [E4]", detail["resources"])
    satin = [m for m in detail["materials"] if m["name"] == "Satin"][0]
    ok(len(satin["fingerprint"] or "") == 64, "detail fingerprints materials [E2]", satin)
    material_detail = result(call("inspect_blend", {"relative_path": SOURCE, "detail": {"kind": "material", "name": "Satin"}}))
    ok(material_detail["fingerprint"] == satin["fingerprint"] and material_detail["users"] == ["Cloth"],
       "material detail", material_detail)
    code, details = error(call("inspect_blend", {"relative_path": SOURCE, "detail": {"kind": "object", "name": "Nope"}}))
    ok(code == "APPEND_ITEM_NOT_FOUND" and details["missing"], "missing detail item", code)
    heavy = result(call("inspect_blend", {"relative_path": SOURCE, "detail": {"kind": "scene", "name": "Heavy"}}))
    ok(heavy["resources"]["evaluated"]["faces"] >= 256 > heavy["resources"]["base"]["faces"],
       "evaluated faces include modifiers [E4]", heavy["resources"])
    target_hash, dirty = digest(root / "target.blend"), bpy.data.is_dirty
    active = result(call("inspect_blend", {"relative_path": "target.blend", "kind": "objects"}))
    ok(active["is_active"] and "Box" in active["names"] and len(bpy.data.libraries) == 0
       and bpy.data.is_dirty == dirty and digest(root / "target.blend") == target_hash,
       "inspect lists the open file from its saved state", active)
    ok(digest(root / SOURCE) == source_hash, "source unchanged after inspect")


def test_refusals(source_hash):
    before = inventory()
    for path, expected in (("../outside.blend", "PATH_OUTSIDE_PROJECT_ROOT"), ("assets/missing.blend", "FILE_NOT_FOUND"),
                           ("target.blend", "SAME_FILE"), ("assets/linking.blend", "LINKED_LIBRARY")):
        code, _ = error(call("append", {"relative_path": path, "items": [{"kind": "object", "name": "Box"}]
                                        if path != "assets/linking.blend" else [{"kind": "object", "name": "Linked Holder"}]},
                             bind=True))
        ok(code == expected, f"append refused: {expected}", code)
    code, details = error(call("append", {"relative_path": SOURCE, "items": [{"kind": "object", "name": "Ghost"}]}, bind=True))
    ok(code == "APPEND_ITEM_NOT_FOUND" and details["missing"][0]["name"] == "Ghost", "missing item refused", details)
    controller().context.append_budget = {"base_vertices": 10}
    code, details = error(call("append", {"relative_path": SOURCE, "items": [{"kind": "scene_objects", "name": "Scene"}]},
                               bind=True))
    ok(code == "BUDGET_EXCEEDED" and details["exceeded"][0]["metric"] == "base_vertices" and details["top"],
       "vertex budget refused before loading [E4]", details)
    controller().context.append_budget = {"evaluated_faces": 200}
    code, details = error(call("append", {"relative_path": SOURCE, "items": [{"kind": "object", "name": "Heavy"}]}, bind=True))
    ok(code == "BUDGET_EXCEEDED" and details["exceeded"][0]["metric"] == "evaluated_faces",
       "subdivision raises evaluated faces over the budget [E4]", details)
    controller().context.append_budget = None
    ok(inventory() == before and len(bpy.data.libraries) == 0, "refusals leave the inventory unchanged")
    original = append_module._verify

    def broken(*_args, **_kwargs):
        raise RuntimeError("injected")
    append_module._verify = broken
    try:
        code, _ = error(call("append", {"relative_path": SOURCE, "items": [{"kind": "scene_objects", "name": "Scene"}]},
                             bind=True))
    finally:
        append_module._verify = original
    ok(code == "APPEND_FAILED" and inventory() == before, "injected failure rolls back completely", code)
    ok(digest(root / SOURCE) == source_hash, "source unchanged after refusals")


def test_dry_run():
    before = inventory()
    plan = result(call("append", {"relative_path": SOURCE, "items": [{"kind": "scene_objects", "name": "Scene"}],
                                  "exclude_types": ["CAMERA", "LIGHT", "EMPTY"], "dry_run": True}))
    excluded = {e["name"] for e in plan["excluded"]}
    kept = {e["name"]: e["reasons"] for e in plan["kept_despite_filter"]}
    ok(plan["dry_run"] and "Cam" in excluded and "Inst" in excluded, "dry run excludes cameras and free empties [E3]", plan)
    ok("driver" in kept.get("Lamp", []) and "parent" in kept.get("Pivot", [])
       and any(r.startswith("constraint") for r in kept.get("Rig", [])), "required objects kept despite the filter [E3]", kept)
    ok(inventory() == before, "dry run changes nothing")


def test_append_scene(source_hash, bound):
    cameras, lights = len(bpy.data.cameras), len(bpy.data.lights)
    args = {"relative_path": SOURCE, "items": [{"kind": "scene_objects", "name": "Scene"}],
            "exclude_types": ["CAMERA", "LIGHT"], "reuse_materials": True, "offset": [10, 0, 0], "target_collection": "Cloth Set"}
    op = uuid4().hex[:16]
    first = result(call("append", args, bind=True, op_id=op))
    target = bpy.data.collections[first["target_collection"]]
    ok(target.name == "Cloth Set" and target.name in bpy.context.scene.collection.children, "target collection linked")
    names = {row["source"]: row["name"] for row in first["objects"]}
    ok(names["Box"] == "Box.001" and first["renamed"] >= 1, "renames are reported", names)
    props = target.children["Props"]
    inner = props.children["Inner"]
    deep = inner.children["Deep"]
    box = bpy.data.objects[names["Box"]]
    ok(props.hide_render and deep.hide_viewport and box.name in props.objects and box.name in inner.objects
       and names["Ball"] in deep.objects, "nested tree, flags and two memberships preserved [E1]")
    ok("Cam" not in names and len(bpy.data.cameras) == cameras, "excluded camera leaves no camera data [E3]")
    ok("Lamp" in names and len(bpy.data.lights) == lights + 1, "required light kept despite the filter [E3]")
    cord, hem, rig = (bpy.data.objects[names[n]] for n in ("Cord", "Hem", "Rig"))
    ok(cord.parent == hem and cord.constraints[0].target == rig, "parent and constraint target remapped")
    driver = [c for c in cord.animation_data.drivers if c.array_index == 2][0]
    ok(driver.driver.variables[0].targets[0].id == bpy.data.objects[names["Lamp"]], "driver target remapped")
    ok(abs(rig.location.x - 11) < 1e-6 and abs(cord.location.x - 0) < 1e-6, "offset moves root objects only", rig.location)
    ok(not bound or hem.modifiers["SD"].is_bound, "surface deform binding survives")
    reports = {m["name"]: m for m in first["materials"]}
    satin = [m for m in first["materials"] if m.get("reused")]
    ok(len(satin) == 1 and satin[0]["reused"] == "Satin Copy"
       and bpy.data.objects[names["Cloth"]].material_slots[0].material.name == "Satin Copy",
       "identical material reused across names [E2]", first["materials"])
    velvet = [m for m in first["materials"] if m["name"].startswith("Velvet")]
    ok(velvet and velvet[0]["result"] == "copy" and velvet[0]["reason"] == "no_identical_material",
       "same name but different value stays a copy [E2]", velvet)
    ok(any(m.get("reason") == "fake_user" for m in reports.values()), "fake-user material stays a copy [E2]", reports)
    ok(len(bpy.data.libraries) == 0 and first["library_entries_removed"] == 1, "library entry removed")
    ok(first["warnings"]["python_drivers"] >= 1, "python drivers reported")
    ok("Library Props" in first["instanced_collections"] and "Library Props" in bpy.data.collections
       and bpy.data.collections["Library Props"] not in bpy.context.scene.collection.children_recursive,
       "instanced collection appended unlinked")
    count = len(bpy.data.objects)
    again = result(call("append", args, bind=True, op_id=op))
    ok(again == first and len(bpy.data.objects) == count, "replay with the same operation_id appends once")
    ok(digest(root / SOURCE) == source_hash, "source unchanged after append")


def test_append_object_and_collection():
    single = result(call("append", {"relative_path": SOURCE, "items": [{"kind": "object", "name": "Cord"}],
                                    "target_collection": "Only Cord"}, bind=True))
    target = bpy.data.collections[single["target_collection"]]
    deps = target.children.get("Dependencies")
    dep_names = {d["name"] for d in single["dependencies"]}
    ok({"Hem", "Rig", "Lamp", "Cloth"} <= dep_names and deps is not None and len(deps.objects) == len(dep_names)
       and len(target.objects) == 1, "single object brings its dependencies into Dependencies", single["dependencies"])
    collection = result(call("append", {"relative_path": SOURCE, "items": [{"kind": "collection", "name": "Props"}],
                                        "reuse_materials": False}, bind=True))
    target = bpy.data.collections[collection["target_collection"]]
    ok(target.name.startswith("Append source") and target.children[0].name.startswith("Props")
       and all(m["result"] == "copy" for m in collection["materials"]), "collection item and reuse off", collection)


def main():
    bound = build_source()
    source_hash = digest(root / SOURCE)
    build_target()
    token = uuid4().hex + uuid4().hex
    bridge_server.start_bridge(18500 + os.getpid() % 200, token, str(root), 30, 120, None)
    try:
        test_inspect(source_hash)
        test_refusals(source_hash)
        test_dry_run()
        test_append_scene(source_hash, bound)
        test_append_object_and_collection()
    finally:
        bridge_server.stop_bridge()
        shutil.rmtree(scratch, ignore_errors=True)
    print(f"append_test: {len(checks)} checks passed (surface deform bound in source: {bound})")


def run_and_report():
    status = {"checks": checks}
    try:
        main()
        status["ok"] = True
    except BaseException as exc:  # noqa: BLE001
        status.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc()[-3000:])
        print(status["trace"])
    if RESULT:
        Path(RESULT).write_text(json.dumps(status, indent=1))
    return status["ok"]


if not run_and_report():
    sys.exit(1)
