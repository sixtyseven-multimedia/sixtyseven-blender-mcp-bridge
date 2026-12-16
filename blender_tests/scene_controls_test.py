"""Scene controls end to end, through the real command queue (protocol 1.8.0).

Runs headless (``blender -b --factory-startup --python``) and in an isolated GUI
instance. The fixture file is built in memory: custom properties with and
without UI data, drivers, constant node groups, an empty used as a slider,
animated, driven, NLA and shared-action controls.
"""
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
from blender_chatgpt_bridge.operations import scene_controls  # noqa: E402

GUI = not bpy.app.background
RESULT = os.environ.get("SCENE_CONTROLS_RESULT")
checks: list[str] = []
scratch = Path(tempfile.mkdtemp(prefix="bridge-controls-test-"))


def ok(condition, label, detail=None):
    if not condition:
        raise AssertionError(f"{label}: {detail!r}")
    checks.append(label)


def controller():
    return bridge_server._controller


def session():
    return controller().queue.session_id


def call(args, *, bind=False, op_id=None, expected=None):
    args = dict(args)
    if bind:
        args["operation_id"] = op_id or uuid4().hex[:16]
        args["expected_session_id"] = expected or session()
    job = controller().queue.submit(str(uuid4()), "scene_controls", args, True,
                                    operation_id=args.get("operation_id"),
                                    expected_session_id=args.get("expected_session_id"))
    controller().execute_pending()
    assert job.event.is_set()
    return job


def result(job):
    assert job.response["ok"], job.response
    return job.response["result"]


def error(job):
    assert not job.response["ok"], job.response
    return job.response["error"]["code"], job.response["error"].get("details") or {}


def add_driver(owner, path, source, source_path, expression="var", index=-1, var_type="SINGLE_PROP"):
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    fc = fc[0] if isinstance(fc, list) else fc
    driver = fc.driver
    driver.type = "SCRIPTED"
    driver.expression = expression
    var = driver.variables.new()
    var.type = var_type
    if var_type == "SINGLE_PROP":
        var.targets[0].id_type = source.id_type if hasattr(source, "id_type") and source.id_type else "SCENE"
        var.targets[0].id = source
        var.targets[0].data_path = source_path
    else:
        var.targets[0].id = source
        var.targets[0].transform_type = "LOC_X"
    return fc


def value_group(name, value, kind="ShaderNodeTree"):
    tree = bpy.data.node_groups.new(name, kind)
    tree.interface.new_socket("Out", in_out="OUTPUT", socket_type="NodeSocketFloat")
    out = tree.nodes.new("NodeGroupOutput")
    node = tree.nodes.new("ShaderNodeValue")
    node.name = node.label = "Aging" if name.startswith("Aging") else "Level"
    node.outputs[0].default_value = value
    tree.links.new(node.outputs[0], out.inputs[0])
    return tree, node


def material(name, group=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    value = mat.node_tree.nodes.new("ShaderNodeValue")
    value.name = "Switch"
    if group is not None:
        node = mat.node_tree.nodes.new("ShaderNodeGroup")
        node.node_tree = group
    return mat


def build():
    bpy.ops.wm.read_homefile(use_empty=True, load_ui=False)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 100
    scene.frame_set(10)
    world = bpy.data.worlds.new("World")
    scene.world = world
    scene["Licht"] = 1.0
    scene.id_properties_ui("Licht").update(min=0.0, max=1.0, default=1.0, description="Main lights")
    scene["Schalter"] = True
    scene.id_properties_ui("Schalter").update(default=True, description="Switch")
    scene["Tint"] = [0.2, 0.4, 0.6]
    scene.id_properties_ui("Tint").update(min=0.0, max=1.0, default=[1.0, 1.0, 1.0], description="Tint")
    scene["_hidden"] = 1.0
    scene["mcp_internal"] = 1.0
    scene["Anim"] = 0.0
    scene.keyframe_insert('["Anim"]', frame=1)
    scene["Anim"] = 1.0
    scene.keyframe_insert('["Anim"]', frame=20)
    scene["DrivenProp"] = 0.0
    world["Haze"] = 0.3
    world.id_properties_ui("Haze").update(min=0.0, max=1.0, default=0.25, description="Haze")
    light = bpy.data.lights.new("Lamp", "POINT")
    lamp = bpy.data.objects.new("Lamp", light)
    scene.collection.objects.link(lamp)
    add_driver(light, "energy", scene, '["Licht"]', "var * 100")
    aging, aging_node = value_group("Aging Ctl", 1.0)
    aging_node["default"] = 0.5
    helper, _ = value_group("Helper", 3.0)
    helper["bridge_control"] = False
    geo, _ = value_group("GeoCtl", 2.0, "GeometryNodeTree")
    m1 = material("M1", aging)
    m2 = material("M2", aging)
    m3 = material("Plain")
    m3["Gloss"] = 0.4
    add_driver(m1.node_tree, 'nodes["Switch"].outputs[0].default_value', scene, '["Licht"]')
    add_driver(scene, '["DrivenProp"]', scene, '["Licht"]')
    mesh = bpy.data.meshes.new("Box")
    mesh.materials.append(m1)  # drivers are evaluated only for data in the depsgraph
    for name in ("A", "B"):
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        obj["Level"] = 2
        obj.id_properties_ui("Level").update(min=0, max=10, default=1, description="Level")
    bpy.data.objects["A"].modifiers.new("geo", "NODES").node_group = geo
    slider = bpy.data.objects.new("Slider", None)
    scene.collection.objects.link(slider)
    add_driver(bpy.data.objects["A"], "location", slider, "", "var", index=2, var_type="TRANSFORMS")
    add_driver(bpy.data.objects["B"], "location", slider, "", "var", index=2, var_type="TRANSFORMS")
    for name in ("NlaHost", "Shared1", "Shared2"):
        obj = bpy.data.objects.new(name, None)
        scene.collection.objects.link(obj)
        obj["Dial"] = 0.0
        obj.id_properties_ui("Dial").update(min=0.0, max=1.0, default=0.0, description="Dial")
    nla = bpy.data.objects["NlaHost"]
    nla.keyframe_insert("location", frame=1)
    track = nla.animation_data.nla_tracks.new()
    track.strips.new("s", 1, nla.animation_data.action)
    s1 = bpy.data.objects["Shared1"]
    s1.keyframe_insert("location", frame=1)
    bpy.data.objects["Shared2"].animation_data_create().action = s1.animation_data.action
    bpy.data.objects["Shared2"].animation_data.action_slot = s1.animation_data.action_slot
    bpy.context.view_layer.update()


def find(rows, label, id_name=None):
    return next(r for r in rows if r["label"] == label and (id_name is None or r["id_name"] == id_name))


def listed():
    return result(call({"action": "list", "limit": 100}))["controls"]


def change(row, **extra):
    return {"control_id": row["control_id"], "expected_revision": row["revision"], **extra}


def test_discovery():
    page = result(call({"action": "list", "limit": 100}))
    rows = page["controls"]
    labels = [r["label"] for r in rows]
    ok(rows[0]["label"] == "Licht" and rows[0]["kind"] == "custom_property", "scene control with most readers first", labels)
    ok("_hidden" not in labels and "mcp_internal" not in labels, "internal properties hidden", labels)
    ok(not any(r["id_name"] == "Helper" for r in rows), "bridge_control=false group hidden")
    aging = find(rows, "Aging", "Aging Ctl")
    ok(aging["kind"] == "node_group_value" and aging["dependents"]["users"] == 2, "constant node group found with users", aging)
    ok(any(r["id_name"] == "GeoCtl" and r["kind"] == "node_group_value" for r in rows), "geometry constant group found")
    slider = next(r for r in rows if r["kind"] == "driver_source")
    ok(slider["id_name"] == "Slider" and slider["read_only"] and "revision" not in slider, "driver source listed read-only", slider)
    levels = [r for r in rows if r["label"] == "Level" and r["kind"] == "custom_property"]
    ok(len(levels) == 2 and levels[0]["control_id"] != levels[1]["control_id"], "same label stays two controls")
    licht = find(rows, "Licht")
    ok(licht["default"] == 1.0 and licht["default_source"] == "ui" and licht["min"] == 0.0, "UI default and range", licht)
    ok(find(rows, "Gloss")["default_source"] is None, "no default without UI data")
    ok(aging["default"] == 0.5 and aging["default_source"] == "node", "node default")
    ok(find(rows, "Anim")["animation"] == "keyframed" and find(rows, "DrivenProp")["animation"] == "driven", "animation states")
    first = result(call({"action": "list", "limit": 2}))
    ok(first["returned"] == 2 and first["truncated"] and first["next_offset"] == 2, "pagination", first)
    kinds = result(call({"action": "list", "kind": "node_group_value"}))
    ok(all(r["kind"] == "node_group_value" for r in kinds["controls"]), "kind filter")
    ok(bpy.data.scenes[0].id_properties_ui("Licht").as_dict()["description"] == "Main lights", "listing keeps UI data")


def test_identification():
    rows = listed()
    licht = find(rows, "Licht")
    got = result(call({"action": "get", "controls": [
        {"control_id": licht["control_id"]},
        {"id_type": "SCENE", "id_name": "Scene", "path": "['Licht']"},
        {"id_type": "SCENE", "id_name": "Scene", "path": '["Nope"]'},
        {"id_type": "OBJECT", "id_name": "A", "path": "location"},
    ]}))["controls"]
    ok(got[0]["revision"] == got[1]["revision"] and len(got[0]["readers"]) == 3, "address forms agree", got[:2])
    ok(got[2]["error"]["code"] == "CONTROL_NOT_FOUND" and got[3]["error"]["code"] == "CONTROL_NOT_FOUND",
       "unknown and free RNA paths refused", got[2:])
    code, _ = error(call({"action": "set", "changes": [{"id_type": "SCENE", "id_name": "Scene", "path": "frame_current",
                                                        "expected_revision": "0" * 20, "value": 5}]}, bind=True))
    ok(code == "CONTROL_NOT_FOUND", "no arbitrary property writes", code)
    code, _ = error(call({"action": "set", "changes": [{"label": "Licht", "expected_revision": "0" * 20, "value": 0}]}, bind=True))
    ok(code == "VALIDATION_ERROR", "label is not an address", code)


def test_set_and_readback():
    scene = bpy.context.scene
    rows = listed()
    licht = find(rows, "Licht")
    done = result(call({"action": "set", "changes": [change(licht, value=0)]}, bind=True))
    row = done["results"][0]
    ok(row["value_before"] == 1.0 and row["value_after"] == 0.0 and row["revision"] != licht["revision"], "set readback", row)
    energy = next(e for e in done["effects"] if e["id_type"] == "LIGHT")
    ok(energy["before"] == 100.0 and energy["after"] == 0.0, "light energy effect", energy)
    node = next(e for e in done["effects"] if e["id_type"] == "MATERIAL")
    ok(node["before"] == 1.0 and node["after"] == 0.0, "material value effect", node)
    ok(scene.frame_current == 10 and done["frame"] == 10, "frame unchanged")
    ok(scene.id_properties_ui("Licht").as_dict()["max"] == 1.0, "UI data kept after write")
    rows = listed()
    code, details = error(call({"action": "set", "changes": [change(find(rows, "Licht"), value=2)]}, bind=True))
    ok(code == "CONTROL_OUT_OF_RANGE", "range enforced", (code, details))
    code, _ = error(call({"action": "set", "changes": [change(find(rows, "Level", "A"), value=2.5)]}, bind=True))
    ok(code == "CONTROL_OUT_OF_RANGE", "int must be integral")
    done = result(call({"action": "set", "changes": [change(find(rows, "Schalter"), value=False),
                                                     change(find(rows, "Tint"), vector=[0.1, 0.1, 0.1]),
                                                     change(find(rows, "Level", "A"), value=7)]}, bind=True))
    ok(scene["Schalter"] is False and abs(scene["Tint"][0] - 0.1) < 1e-6 and bpy.data.objects["A"]["Level"] == 7
       and bpy.data.objects["B"]["Level"] == 2, "bool, vector and int batch", done["results"])
    aging = find(rows, "Aging", "Aging Ctl")
    done = result(call({"action": "set", "changes": [change(aging, value=0.25)]}, bind=True))
    ok(done["results"][0]["users"]["count"] == 2 and "note" in done["results"][0]["users"], "node group readback users")


def test_batches():
    scene = bpy.context.scene
    rows = listed()
    before = (scene["Licht"], bpy.data.worlds["World"]["Haze"])
    code, details = error(call({"action": "set", "changes": [change(find(rows, "Licht"), value=0.5),
                                                             change(find(rows, "Haze"), value=0.9),
                                                             change(find(rows, "Level", "B"), value=99)]}, bind=True))
    ok(code == "CONTROL_BATCH_REJECTED" and details["entries"][0]["index"] == 2, "invalid entry rejects batch", details)
    ok((scene["Licht"], bpy.data.worlds["World"]["Haze"]) == before, "nothing changed on rejection")
    code, details = error(call({"action": "set", "changes": [change(find(rows, "Licht"), value=0.5),
                                                             change(find(rows, "Licht"), value=0.6)]}, bind=True))
    ok(code == "CONTROL_BATCH_REJECTED", "duplicates rejected", details)
    scene_controls.FAULT["fail_at"] = 1
    try:
        code, details = error(call({"action": "set", "changes": [change(find(rows, "Licht"), value=0.5),
                                                                 change(find(rows, "Haze"), value=0.9)]}, bind=True))
    finally:
        scene_controls.FAULT["fail_at"] = None
    ok(code == "CONTROL_BATCH_FAILED" and details["rolled_back"], "write failure rolled back", details)
    after = listed()
    ok((scene["Licht"], bpy.data.worlds["World"]["Haze"]) == before
       and find(after, "Licht")["revision"] == find(rows, "Licht")["revision"]
       and find(after, "Haze")["revision"] == find(rows, "Haze")["revision"], "values and revisions restored")
    stale = change(find(rows, "Licht"), value=0.3)
    result(call({"action": "set", "changes": [change(find(rows, "Licht"), value=0.4)]}, bind=True))
    code, details = error(call({"action": "set", "changes": [stale]}, bind=True))
    ok(code == "CONTROL_REVISION_CONFLICT" and details["current_value"] == 0.4 and scene["Licht"] == 0.4,
       "stale revision refused", details)


def test_replay_and_session():
    rows = listed()
    args = {"action": "set", "changes": [change(find(rows, "Haze"), value=0.6)]}
    first = call(args, bind=True, op_id="ctl-replay")
    second = call(args, bind=True, op_id="ctl-replay")
    ok(first.response == second.response or second.response["result"] == first.response["result"],
       "replay returns the first result")
    try:
        call({"action": "set", "changes": [change(find(rows, "Haze"), value=0.7)]}, bind=True, op_id="ctl-replay")
        conflict = None
    except bridge_server.BridgeError as exc:
        conflict = exc.code
    ok(conflict == "OPERATION_CONFLICT", "reused operation id with other args refused", conflict)
    try:
        call(args, bind=True, expected=str(uuid4()))
        mismatch = None
    except bridge_server.BridgeError as exc:
        mismatch = exc.code
    ok(mismatch == "OPERATION_CONFLICT", "foreign session refused", mismatch)
    ok(abs(bpy.data.worlds["World"]["Haze"] - 0.6) < 1e-6, "written once")


def signatures(owner, skip):
    ad = owner.animation_data
    bag = scene_controls._channelbag(ad)
    return {(fc.data_path, fc.array_index): [tuple(k.co) + (k.interpolation,) for k in fc.keyframe_points]
            for fc in bag.fcurves if fc.data_path != skip}


def test_animation():
    scene = bpy.context.scene
    rows = listed()
    code, details = error(call({"action": "set", "changes": [change(find(rows, "Anim"), value=0.5)]}, bind=True))
    ok(code == "CONTROL_ANIMATED", "keyed control refuses set", details)
    code, _ = error(call({"action": "set", "changes": [change(find(rows, "DrivenProp"), value=0.5)]}, bind=True))
    ok(code == "CONTROL_DRIVEN", "driven control refuses set")
    code, _ = error(call({"action": "keyframe", "changes": [change(find(rows, "Dial", "NlaHost"), frame=5, value=1)]}, bind=True))
    ok(code == "CONTROL_NLA", "NLA refused")
    code, _ = error(call({"action": "keyframe", "changes": [change(find(rows, "Dial", "Shared1"), frame=5, value=1)]}, bind=True))
    ok(code == "CONTROL_ACTION_SHARED", "shared action refused")
    others = signatures(scene, '["Licht"]')
    action = scene.animation_data.action
    licht = find(rows, "Licht")
    done = result(call({"action": "keyframe", "changes": [change(licht, frame=48, value=1),
                                                          {**change(licht, frame=1, value=0)}]}, bind=True))
    ok(scene.animation_data.action == action and signatures(scene, '["Licht"]') == others,
       "keyframe leaves other curves untouched", done)
    curve = scene_controls._fcurves(scene, '["Licht"]')[0]
    ok([tuple(k.co) for k in curve.keyframe_points] == [(1.0, 0.0), (48.0, 1.0)]
       and all(k.interpolation == "CONSTANT" for k in curve.keyframe_points), "keys and interpolation")
    ok(scene.frame_current == 10 and scene["Licht"] == 0.0, "value follows animation at current frame", scene["Licht"])
    rows = listed()
    code, _ = error(call({"action": "set", "changes": [change(find(rows, "Licht"), value=0.5)]}, bind=True))
    ok(code == "CONTROL_ANIMATED", "now keyed, set refused")
    result(call({"action": "keyframe", "changes": [change(find(rows, "Licht"), frame=1, remove=True)]}, bind=True))
    ok([tuple(k.co) for k in curve.keyframe_points] == [(48.0, 1.0)], "remove takes exactly one key")
    code, _ = error(call({"action": "keyframe", "changes": [change(listed()[0], frame=3, remove=True)]}, bind=True))
    ok(code == "CONTROL_NOT_FOUND", "remove without key refused")
    world = bpy.data.worlds["World"]
    rows = listed()
    actions = set(bpy.data.actions.keys())
    scene_controls.FAULT["fail_at"] = 1
    try:
        code, details = error(call({"action": "keyframe", "changes": [change(find(rows, "Haze"), frame=5, value=1),
                                                                      change(find(rows, "Level", "B"), frame=5, value=3)]},
                                   bind=True))
    finally:
        scene_controls.FAULT["fail_at"] = None
    ok(code == "CONTROL_BATCH_FAILED" and world.animation_data is None and set(bpy.data.actions.keys()) == actions,
       "new action removed on rollback", details)
    done = result(call({"action": "keyframe", "changes": [change(find(rows, "Haze"), frame=5, value=1,
                                                                 interpolation="LINEAR")]}, bind=True))
    ok(done["results"][0]["created_action"] == "World Controls" and world.animation_data.action.get("mcp_controls"),
       "new action named and signed", done["results"][0])


def test_reset():
    rows = listed()
    done = result(call({"action": "reset", "changes": [change(find(rows, "Level", "B"))]}, bind=True))
    ok(bpy.data.objects["B"]["Level"] == 1 and done["results"][0]["value_after"] == 1, "reset to UI default")
    code, _ = error(call({"action": "reset", "changes": [change(find(rows, "Gloss"))]}, bind=True))
    ok(code == "CONTROL_NO_DEFAULT", "no reset without defined default")
    result(call({"action": "reset", "changes": [change(find(rows, "Aging", "Aging Ctl"))]}, bind=True))
    ok(abs(bpy.data.node_groups["Aging Ctl"].nodes["Aging"].outputs[0].default_value - 0.5) < 1e-6, "reset to node default")
    code, _ = error(call({"action": "reset", "changes": [{"control_id": next(r for r in rows if r["kind"] == "driver_source")["control_id"],
                                                         "expected_revision": "0" * 20}]}, bind=True))
    ok(code == "CONTROL_TYPE_UNSUPPORTED", "driver sources stay read-only")


def test_status_summary():
    from blender_chatgpt_bridge.operations import status
    summary = status.get_status({}, controller().context)["controls_summary"]
    ok(summary["count"] >= 8 and len(summary["top"]) == 5, "status controls_summary", summary)


def main():
    build()
    token = uuid4().hex + uuid4().hex
    bridge_server.start_bridge(18900 + os.getpid() % 90, token, str(scratch), 30, 120, None)
    try:
        test_discovery()
        test_identification()
        test_set_and_readback()
        test_batches()
        test_replay_and_session()
        test_animation()
        test_reset()
        test_status_summary()
    finally:
        bridge_server.stop_bridge()
        shutil.rmtree(scratch, ignore_errors=True)
    print(f"scene_controls_test ({'gui' if GUI else 'background'}): {len(checks)} checks passed")


def run_and_report():
    status = {"mode": "gui" if GUI else "background", "checks": checks}
    try:
        main()
        status["ok"] = True
    except BaseException as exc:  # noqa: BLE001
        status.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc()[-3000:])
        print(status["trace"])
    if RESULT:
        Path(RESULT).write_text(json.dumps(status, indent=1))
    return status["ok"]


if GUI:
    def _tick():
        passed = run_and_report()
        bpy.ops.wm.quit_blender() if passed else os._exit(1)
        return None
    bpy.app.timers.register(_tick, first_interval=1.0)
elif not run_and_report():
    sys.exit(1)
