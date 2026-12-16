"""File and scene management end to end, through the real command queue.

Runs headless (``blender -b --factory-startup --python``) and in an isolated
GUI instance (``blender --factory-startup --python``), where the test body runs
from a timer like bridge commands do. Everything happens in a throwaway project
folder under the system temp directory.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path
from uuid import uuid4

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_addon"))
from blender_chatgpt_bridge import bridge_server  # noqa: E402
from blender_chatgpt_bridge.operations import documents  # noqa: E402

GUI = not bpy.app.background
RESULT = os.environ.get("FILE_SCENE_RESULT")
checks: list[str] = []
scratch = Path(tempfile.mkdtemp(prefix="bridge-files-test-"))
root = scratch / "project"
outside = scratch / "outside"
loads = {"count": 0}


def ok(condition, label, detail=None):
    if not condition:
        raise AssertionError(f"{label}: {detail!r}")
    checks.append(label)


def controller():
    return bridge_server._controller


def session():
    return controller().queue.session_id


def call(operation, args=None, *, bind=False, op_id=None, expected=None, run=True):
    args = dict(args or {})
    if bind:
        args["operation_id"] = op_id or uuid4().hex[:16]
        args["expected_session_id"] = expected or session()
    queue = controller().queue
    job = queue.submit(str(uuid4()), operation, args, bridge_server.is_mutating(operation),
                       operation_id=args.get("operation_id"), expected_session_id=args.get("expected_session_id"))
    if run:
        controller().execute_pending()
        assert job.event.is_set(), operation
    return job, args


def result(job):
    response = job.response
    assert response["ok"], response
    return response["result"]


def error(job):
    response = job.response
    assert not response["ok"], response
    return response["error"]["code"], response["error"].get("details") or {}


def refused(submit):
    """Code of a request the queue rejects at admission (the HTTP layer returns it as an error)."""
    try:
        submit()
    except bridge_server.BridgeError as exc:
        return exc.code
    return None


@bpy.app.handlers.persistent
def counter(*_args):
    loads["count"] += 1


def build_fixtures():
    root.mkdir(parents=True)
    outside.mkdir()
    (root / "sub").mkdir()
    bpy.ops.wm.read_homefile(use_empty=True, load_ui=False)
    bpy.data.objects.new("CubeA", bpy.data.meshes.new("MeshA"))
    bpy.context.scene.collection.objects.link(bpy.data.objects["CubeA"])
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "a.blend"))
    bpy.data.objects["CubeA"].name = "SphereB"
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "b.blend"))
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "sub" / "c.blend"))
    bpy.ops.wm.save_as_mainfile(filepath=str(outside / "x.blend"))
    (root / "corrupt.blend").write_bytes(b"BLENDER-v504RENDH" + os.urandom(2048))
    (root / "trunc.blend").write_bytes((root / "a.blend").read_bytes()[:3000])
    (root / "notes.txt").write_text("not a blend")
    (root / "Umlaut-\u00e4.blend").write_bytes((root / "a.blend").read_bytes())
    linked = False
    if sys.platform == "win32":
        import _winapi
        try:
            _winapi.CreateJunction(str(outside), str(root / "linked"))
            linked = True
        except OSError:
            pass
    else:
        os.symlink(outside, root / "linked")
        linked = True
    old = time.time() - 3600
    os.utime(root / "b.blend", (old, old))
    bpy.ops.wm.open_mainfile(filepath=str(root / "a.blend"), load_ui=False)
    return linked


def test_paths_and_listing(linked):
    files = result(call("list_files", {})[0])
    names = [row["relative_path"] for row in files["files"]]
    ok(names == ["a.blend", "b.blend", "corrupt.blend", "sub/c.blend", "trunc.blend"], "list by name", names)
    ok(files["skipped_unsupported_names"] == 1, "unsupported names are counted, not listed", files)
    ok(not linked or files["skipped_links"] >= 1, "junction or symlink skipped", files)
    ok([r for r in files["files"] if r["is_active"]][0]["relative_path"] == "a.blend", "active file marked")
    newest = result(call("list_files", {"sort": "modified"})[0])["files"]
    ok(newest[-1]["relative_path"] == "b.blend", "sort by modified, newest first", newest)
    page = result(call("list_files", {"limit": 2, "offset": 2})[0])
    ok(len(page["files"]) == 2 and page["truncated"] and page["next_offset"] == 4 and page["total"] == 5, "pagination", page)
    last = result(call("list_files", {"limit": 2, "offset": 4})[0])
    ok(not last["truncated"] and last["next_offset"] is None, "last page not truncated", last)
    sub = result(call("list_files", {"subfolder": "sub"})[0])
    ok([r["relative_path"] for r in sub["files"]] == ["sub/c.blend"], "subfolder filter", sub)
    for bad in ("../outside", "C:/Windows", "\\\\server\\share", "sub/../..", "linked"):
        code, _ = error(call("list_files", {"subfolder": bad})[0])
        ok(code in {"PATH_OUTSIDE_PROJECT_ROOT", "FILE_NOT_FOUND"} and (bad != "linked" or not linked or code == "PATH_OUTSIDE_PROJECT_ROOT"),
           f"subfolder refused: {bad}", code)
    for bad in ("../outside/x.blend", str(outside / "x.blend"), "linked/x.blend", "notes.txt", "CON.blend", "missing.blend"):
        code, _ = error(call("manage_file", {"action": "open", "relative_path": bad}, bind=True)[0])
        ok(code in {"PATH_OUTSIDE_PROJECT_ROOT", "VALIDATION_ERROR", "FILE_NOT_FOUND"}, f"open refused: {bad}", code)
    ok(documents.same_file(bpy.data.filepath, root / "a.blend"), "refused opens left the document alone")


def test_baseline_and_save():
    # The bridge recorded a.blend's on-disk state when it started.
    stamp = time.time() + 5
    os.utime(root / "a.blend", (stamp, stamp))
    status = result(call("get_status")[0])
    ok(status["file_changed_externally"] == "modified", "external change seen from bridge start", status)
    code, details = error(call("manage_file", {"action": "save"}, bind=True)[0])
    ok(code == "FILE_CHANGED_EXTERNALLY" and details["change"] == "modified", "save refuses external change", code)
    done = result(call("manage_file", {"action": "save", "overwrite_external_changes": True}, bind=True)[0])
    ok(done["external_change"] is None and not done["has_unsaved_changes"] and not done["session_changed"], "explicit overwrite", done)


def test_dirty_switch_and_retry():
    before = session()
    _, edit = call("create_primitive", {"primitive_type": "cube", "name": "Edit"})
    ok(result(call("get_status")[0])["has_unsaved_changes"], "bridge edits mark the document unsaved")
    code, _ = error(call("manage_file", {"action": "open", "relative_path": "b.blend"}, bind=True)[0])
    ok(code == "UNSAVED_CHANGES", "open refuses unsaved changes", code)
    code, _ = error(call("manage_file", {"action": "new"}, bind=True)[0])
    ok(code == "UNSAVED_CHANGES", "new refuses unsaved changes", code)
    # A write queued against the old document must not reach the new one.
    open_job, open_args = call("manage_file", {"action": "open", "relative_path": "b.blend", "discard_unsaved": True},
                               bind=True, op_id="open-b", run=False)
    stale, _ = call("create_primitive", {"primitive_type": "cube", "name": "Stale"}, run=False)
    loads["count"] = 0
    controller().execute_pending()
    opened = result(open_job)
    ok(opened["changed"] and opened["session_changed"] and opened["previous_session_id"] == before
       and opened["session_id"] == session() != before, "open rotates the session", opened)
    ok(opened["relative_path"] == "b.blend" and not opened["has_unsaved_changes"] and opened["scripts_disabled"], "open reports file", opened)
    ok(error(stale)[0] == "OPERATION_CONFLICT" and "Stale" not in bpy.data.objects, "queued stale write refused")
    ok(loads["count"] == 1, "one load", loads)
    # Retry after a lost response: same operation_id and the old session id replay the result.
    retry, _ = call("manage_file", {k: v for k, v in open_args.items() if k not in ("operation_id", "expected_session_id")},
                    bind=True, op_id="open-b", expected=before)
    ok(retry.response == open_job.response and loads["count"] == 1, "retry replays without reloading")
    status = controller().queue.operation_status(operation_id="open-b")
    ok(status["state"] == "succeeded" and status["session_id"] == session(), "operation status after switch", status)
    changed = dict(open_args, discard_unsaved=False)
    ok(refused(lambda: call("manage_file", {k: v for k, v in changed.items() if k not in ("operation_id", "expected_session_id")},
                            bind=True, op_id="open-b", expected=before)) == "OPERATION_CONFLICT",
       "reused id with different arguments refused")
    ok(refused(lambda: call("create_primitive", {"primitive_type": "cube", "name": "X", "operation_id": "x1",
                                                 "expected_session_id": before})) == "OPERATION_CONFLICT",
       "old session id refused for other writes")
    # Opening the already open, unchanged file again is a no-op.
    again = result(call("manage_file", {"action": "open", "relative_path": "b.blend"}, bind=True)[0])
    ok(not again["changed"] and not again["session_changed"] and loads["count"] == 1, "redundant open is a no-op", again)


def test_failed_loads():
    for name in ("corrupt.blend", "trunc.blend"):
        before, path = session(), bpy.data.filepath
        objects = sorted(o.name for o in bpy.data.objects)
        job, _ = call("manage_file", {"action": "open", "relative_path": name}, bind=True)
        code, details = error(job)
        ok(code == "FILE_UNREADABLE" and details.get("session_id") == before, f"{name} refused", (code, details))
        ok(session() == before and bpy.data.filepath == path and sorted(o.name for o in bpy.data.objects) == objects,
           f"{name}: document and session unchanged")
        status = result(call("get_status")[0])
        ok(status["session_id"] == before and status["blend_filepath"] == "b.blend", f"{name}: status consistent", status)


def test_new_save_as_copy():
    before = session()
    created = result(call("manage_file", {"action": "new"}, bind=True)[0])
    ok(created["untitled"] and created["relative_path"] is None and created["session_id"] != before, "new", created)
    ok(error(call("manage_file", {"action": "save"}, bind=True)[0])[0] == "NO_ACTIVE_FILE", "save needs a path")
    original = (root / "a.blend").read_bytes()
    code, _ = error(call("manage_file", {"action": "save_as", "relative_path": "a.blend"}, bind=True)[0])
    ok(code == "TARGET_ALREADY_EXISTS" and (root / "a.blend").read_bytes() == original, "save_as never overwrites")
    code, _ = error(call("manage_file", {"action": "save_as", "relative_path": "deep/n.blend"}, bind=True)[0])
    ok(code == "INVALID_REQUEST", "missing folder needs create_directories")
    bpy.data.objects.new("Fresh", None)
    session_before = session()
    saved = result(call("manage_file", {"action": "save_as", "relative_path": "deep/n.blend", "create_directories": True},
                        bind=True)[0])
    ok(saved["relative_path"] == "deep/n.blend" and documents.same_file(bpy.data.filepath, root / "deep" / "n.blend")
       and saved["session_id"] == session_before and not saved["has_unsaved_changes"], "save_as switches the active file", saved)
    copied = result(call("save_copy", {"relative_path": "copy.blend"})[0])
    ok(copied["relative_path"] == "copy.blend" and documents.same_file(bpy.data.filepath, root / "deep" / "n.blend"), "save_copy keeps the active file")
    ok(result(call("get_status")[0])["file_changed_externally"] is None, "save_copy does not disturb the baseline")


def test_python_drivers():
    obj = bpy.data.objects.new("Driven", None)
    bpy.context.scene.collection.objects.link(obj)
    curve = obj.driver_add("location", 0)
    curve.driver.type = "SCRIPTED"
    curve.driver.expression = "__import__('os').getpid() * 0"
    text = bpy.data.texts.new("auto.py")
    text.use_module = True
    result(call("manage_file", {"action": "save_as", "relative_path": "py.blend"}, bind=True)[0])
    result(call("manage_file", {"action": "open", "relative_path": "b.blend"}, bind=True)[0])
    opened = result(call("manage_file", {"action": "open", "relative_path": "py.blend"}, bind=True)[0])
    ok(opened["python_drivers"] == 1 and opened["registered_scripts"] == 1 and opened["warnings"], "python drivers reported", opened)
    ok(opened["python_driver_examples"] == ["Driven:location"], "driver example", opened)


def test_outside_load_rotates():
    before = session()
    bpy.ops.wm.open_mainfile(filepath=str(root / "a.blend"), load_ui=False)  # e.g. File > Open in the UI
    ok(session() != before and not result(call("get_status")[0])["has_unsaved_changes"], "UI loads rotate the session too")


def test_purge():
    result(call("manage_file", {"action": "new", "discard_unsaved": True}, bind=True)[0])
    material = bpy.data.materials.new("OnlyOnOrphan")
    orphan = bpy.data.meshes.new("OrphanMesh")
    orphan.materials.append(material)
    keep = bpy.data.meshes.new("KeptMesh")
    keep.use_fake_user = True
    preview = result(call("purge_orphans", {"action": "preview"})[0])
    names = preview["names"]
    ok("Mesh:OrphanMesh" in names and "Material:OnlyOnOrphan" in names and "Mesh:KeptMesh" not in names, "recursive preview", names)
    flat = result(call("purge_orphans", {"action": "preview", "recursive": False})[0])
    ok("Material:OnlyOnOrphan" not in flat["names"], "non-recursive preview", flat["names"])
    ok(error(call("purge_orphans", {"action": "apply", "purge_token": preview["purge_token"]})[0])[0] == "VALIDATION_ERROR",
       "apply needs operation binding")
    bpy.data.meshes.new("LateOrphan")
    code, details = error(call("purge_orphans", {"action": "apply", "purge_token": preview["purge_token"]}, bind=True)[0])
    ok(code == "PURGE_SET_CHANGED" and "Mesh:LateOrphan" in details["names"], "changed set refused", code)
    again = result(call("purge_orphans", {"action": "preview"})[0])
    applied = result(call("purge_orphans", {"action": "apply", "purge_token": again["purge_token"]}, bind=True)[0])
    ok(applied["removed"] == again["total"] and "OrphanMesh" not in bpy.data.meshes and "KeptMesh" in bpy.data.meshes
       and "OnlyOnOrphan" not in bpy.data.materials, "apply removes exactly the preview", applied)
    ok(result(call("get_status")[0])["has_unsaved_changes"], "purge marks unsaved")


def test_scenes():
    scenes = lambda: sorted(s.name for s in bpy.data.scenes)  # noqa: E731
    first = documents._active_scene().name
    made = result(call("manage_scenes", {"action": "create", "name": "Second"}, bind=True)[0])
    ok("Second" in made["scenes"] and made["active_scene"] == first, "create empty scene", made)
    ok(error(call("manage_scenes", {"action": "create", "name": "Second"}, bind=True)[0])[0] == "TARGET_ALREADY_EXISTS", "duplicate name")
    ok(error(call("manage_scenes", {"action": "delete", "name": first, "confirm": True}, bind=True)[0])[0] == "SCENE_PROTECTED",
       "active scene protected")
    bpy.data.scenes[first].background_set = bpy.data.scenes["Second"]
    ok(error(call("manage_scenes", {"action": "delete", "name": "Second", "confirm": True}, bind=True)[0])[0] == "SCENE_IN_USE",
       "referenced scene protected")
    bpy.data.scenes[first].background_set = None
    second = bpy.data.scenes["Second"]
    solo = bpy.data.objects.new("OnlyInSecond", None)
    second.collection.objects.link(solo)
    code, details = error(call("manage_scenes", {"action": "delete", "name": "Second"}, bind=True)[0])
    ok(code == "CONFIRMATION_REQUIRED" and details["objects_only_in_scene"] == 1, "delete needs confirm", details)
    gone = result(call("manage_scenes", {"action": "delete", "name": "Second", "confirm": True}, bind=True)[0])
    ok("Second" not in scenes() and gone["objects_only_in_scene"] == 1, "delete with confirm", gone)
    ok(error(call("manage_scenes", {"action": "delete", "name": first, "confirm": True}, bind=True)[0])[0] == "SCENE_PROTECTED",
       "last scene protected")
    ok(error(call("manage_scenes", {"action": "switch", "name": "Nope"}, bind=True)[0])[0] == "SCENE_NOT_FOUND", "unknown scene")
    status = result(call("get_status")[0])
    ok(status["scenes"] == scenes() and status["scene_count"] == len(scenes()), "status lists scenes", status)
    copy = result(call("manage_scenes", {"action": "create", "name": "Copy", "mode": "link_copy", "activate": True}, bind=True)[0])
    ok(copy["active_scene"] == "Copy" and documents._active_scene().name == "Copy", "linked copy activated", copy)
    switched = result(call("manage_scenes", {"action": "switch", "name": first}, bind=True)[0])
    ok(switched["active_scene"] == first, "switch scene", switched)
    full = result(call("manage_scenes", {"action": "create", "name": "Full", "mode": "full_copy"}, bind=True)[0])
    ok(full["active_scene"] == first and "Full" in scenes(), "full copy keeps the active scene", full)


def test_export_isolation():
    result(call("manage_file", {"action": "open", "relative_path": "b.blend", "discard_unsaved": True}, bind=True)[0])
    scene = bpy.context.scene
    camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    started = result(call("start_export", {"name": "iso", "format": "png", "width": 64, "height": 64, "engine": "WORKBENCH",
                                            "frame_start": 1, "frame_end": 2}, bind=True)[0])
    ok(started["state"] == "running", "export started", started)
    result(call("manage_file", {"action": "open", "relative_path": "a.blend", "discard_unsaved": True}, bind=True)[0])
    deadline = time.monotonic() + 120
    state = None
    while time.monotonic() < deadline:
        state = result(call("get_export", {"name": "iso"})[0])
        if state["state"] not in ("running", "encoding"):
            break
        time.sleep(0.5)
    ok(state["state"] == "done" and state["done"] == 2, "export finished after a document switch", state)


def main():
    linked = build_fixtures()
    token = uuid4().hex + uuid4().hex
    bridge_server.start_bridge(18700 + os.getpid() % 200, token, str(root), 30, 120, None)
    bpy.app.handlers.load_post.append(counter)
    try:
        test_paths_and_listing(linked)
        test_baseline_and_save()
        test_dirty_switch_and_retry()
        test_failed_loads()
        test_new_save_as_copy()
        test_python_drivers()
        test_outside_load_rotates()
        test_purge()
        test_scenes()
        if os.environ.get("FILE_SCENE_SKIP_EXPORT") != "1":
            test_export_isolation()
    finally:
        if counter in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(counter)
        bridge_server.stop_bridge()
        shutil.rmtree(scratch, ignore_errors=True)
    print(f"file_scene_test ({'gui' if GUI else 'background'}): {len(checks)} checks passed")


def run_and_report():
    status = {"mode": "gui" if GUI else "background", "checks": checks}
    try:
        main()
        status["ok"] = True
    except BaseException as exc:  # noqa: BLE001
        status.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc()[-2000:])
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
