"""Run H8 integration witnesses only in a fresh, isolated Blender GUI."""
import base64
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time
import traceback

import bpy

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(os.environ["H8_TECH_RUN"]).resolve()
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.mesh_transaction import edit_working_mesh
from blender_chatgpt_bridge.native_ops import object_mode_context
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import mesh_revision
from blender_chatgpt_bridge.transaction import Checkpoints


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def fail(*_args):
    raise BridgeError("GEOMETRY_REJECTED", "Generated pre/post publication fault.")


def expect_fault(fn):
    try:
        fn()
    except BridgeError as error:
        check(error.code == "GEOMETRY_REJECTED" and error.details["recovery"] == "rolled_back",
              "Unexpected rollback result")
        return
    raise AssertionError("Expected injected error")


def inventory():
    return (set(bpy.data.scenes.keys()), set(bpy.data.objects.keys()), set(bpy.data.meshes.keys()),
            set(bpy.data.cameras.keys()), set(bpy.data.worlds.keys()))


def render_witness(scene, source, ctx):
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_percentage = 60
    scene.render.filepath = "//h8-original"
    camera = scene.camera
    frozen = inventory()
    images = []
    for mode in ("scene", "solid", "matcap", "wireframe", "solid_wire"):
        parameters = dict(width=96, height=96, samples=8, format="png", view_mode=mode)
        if mode != "scene":
            parameters.update(view="iso", focus_names=[source.name])
        started = time.monotonic()
        result = dispatch("render_preview", parameters, ctx)
        png = base64.b64decode(result["image_base64"], validate=True)
        check(png.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II", png[16:24]) == (96, 96), "Invalid PNG")
        check(png not in images, "Modes produced the same image")
        images.append(png)
        check(inventory() == frozen and bpy.context.scene == scene and scene.camera == camera
              and scene.render.resolution_percentage == 60 and scene.render.filepath == "//h8-original",
              f"Render leaked state: {mode}")
        yield {"mode": mode, "bytes": len(png), "elapsed_ms": round((time.monotonic() - started) * 1000)}


def run():
    report = {"blender": bpy.app.version_string, "main_thread": threading.current_thread() is threading.main_thread(),
              "background": bpy.app.background, "status": "in_progress"}
    destination = RUN / "technical.json"

    def record():
        destination.write_text(json.dumps(report, indent=2), encoding="utf-8")

    try:
        check(report["main_thread"] and not bpy.app.background and not bpy.data.filepath, "Expected isolated GUI")
        for category, folder in (("CONFIG", "config"), ("SCRIPTS", "scripts"), ("DATAFILES", "datafiles")):
            check(Path(bpy.utils.user_resource(category)).resolve() == RUN / folder, "Profile not isolated")
        record()
        ctx = BridgeContext(str(RUN), str(RUN / "tmp"))
        scene = bpy.context.scene
        src = bpy.data.objects["Cube"]
        revision = mesh_revision(src.data)
        baseline = inventory()

        def move(data):
            data.vertices[0].co.x += .25
            data.update()

        expect_fault(lambda: edit_working_mesh(bpy, src, revision, move, fail, new_name="Rejected"))
        expect_fault(lambda: edit_working_mesh(bpy, src, revision, move, lambda _: None,
                                               new_name="Rejected", after_publish=fail))
        check(inventory() == baseline and mesh_revision(src.data) == revision, "Failure left scene changes")
        parent = bpy.data.objects.new("H8 Witness Parent", None)
        scene.collection.objects.link(parent)
        src.parent = parent
        copy, _ = edit_working_mesh(bpy, src, revision, move, lambda _: None, new_name="H8 Detached")
        check(copy.data != src.data and copy.parent == parent and set(copy.users_collection) == set(src.users_collection),
              "Detached copy changed parent or collection relations")
        check(mesh_revision(src.data) == revision, "Original mesh was edited by new_object")
        report["transaction"] = {"before_publication_rollback": True, "after_publication_rollback": True,
                                 "new_object_relationships": True}
        record()

        checkpoints = Checkpoints("witness")
        data_snapshot = lambda data: json.dumps([list(v.co) for v in data.vertices]).encode()
        before_in_place = mesh_revision(copy.data)
        expect_fault(lambda: edit_working_mesh(bpy, copy, before_in_place, move, lambda _: None,
            checkpoints=checkpoints, snapshot=data_snapshot, after_publish=fail))
        check(mesh_revision(copy.data) == before_in_place, "In-place rollback failed")
        _, key = edit_working_mesh(bpy, copy, before_in_place, move, lambda _: None,
                                   checkpoints=checkpoints, snapshot=data_snapshot)
        entry = checkpoints.verify(key, "witness", copy.session_uid, mesh_revision(copy.data))
        check(entry.before == before_in_place and len(entry.payload) > 0, "Checkpoint is not bound to prior revision")
        try:
            checkpoints.verify(key, "witness", copy.session_uid, before_in_place)
        except BridgeError as error:
            check(error.code == "REVISION_CONFLICT", "Incorrect stale checkpoint failure")
        else:
            raise AssertionError("Stale checkpoint was accepted")
        report["transaction"]["in_place_rollback"] = True
        report["checkpoint"] = {"bound": True, "stale_rejected": True, "payload_bytes": len(entry.payload)}
        record()

        bpy.context.view_layer.objects.active = src
        src.select_set(True)
        copy.select_set(False)
        check(bpy.ops.object.mode_set(mode="EDIT") == {"FINISHED"}, "Could not enter test edit mode")
        try:
            with object_mode_context(bpy, bpy.context.view_layer, copy):
                check(bpy.context.object == copy and copy.mode == "OBJECT", "Wrong operator context")
                raise ValueError("Synthetic operator fault")
        except ValueError:
            pass
        check(bpy.context.view_layer.objects.active == src and src.mode == "EDIT"
              and src.select_get() and not copy.select_get(), "Context failed to restore")
        check(bpy.ops.object.mode_set(mode="OBJECT") == {"FINISHED"}, "Could not leave test edit mode")
        report["context_restored"] = True
        record()

        if os.environ.get("H8_TECH_CHECKPOINT_ONLY") != "1":
            report["preview"] = []
            for witness in render_witness(scene, src, ctx):
                report["preview"].append(witness)
                record()

        # Create undo states solely for the isolated experiment. Checkpoints never live in bpy data.
        def undo_result(operation):
            check(operation.poll() and operation() == {"FINISHED"}, "Undo/redo unavailable in test GUI")

        check(bpy.ops.ed.undo_push(message="H8 technical baseline") == {"FINISHED"}, "Cannot mark baseline")
        previous = mesh_revision(copy.data)
        copy.data.vertices[0].co.x += .125
        copy.data.update()
        changed = mesh_revision(copy.data)
        detached_name = copy.name
        check(changed != previous, "Undo witness did not change")
        check(bpy.ops.ed.undo_push(message="H8 technical changed") == {"FINISHED"}, "Cannot mark change")
        undo_result(bpy.ops.ed.undo)
        check(mesh_revision(bpy.data.objects[detached_name].data) == previous, "Undo did not restore mesh")
        check(checkpoints.verify(key, "witness", entry.target_id, entry.after) == entry, "Undo altered checkpoint bytes")
        undo_result(bpy.ops.ed.redo)
        check(mesh_revision(bpy.data.objects[detached_name].data) == changed, "Redo did not restore edit")
        for index in range(10):
            newest = checkpoints.remember(entry.target_id, str(index), str(index + 1), b"technical")
        check(checkpoints.verify(newest, "witness", entry.target_id, "10").payload == b"technical",
              "Latest checkpoint is unavailable")
        try:
            checkpoints.verify(key, "witness", entry.target_id, entry.after)
        except BridgeError as error:
            check(error.code == "REVISION_CONFLICT", "Incorrect eviction failure")
        else:
            raise AssertionError("Old checkpoint survived FIFO eviction")
        check(not Checkpoints("replacement")._entries, "Checkpoint survived session replacement")
        report["checkpoint"].update(undo=True, redo=True, fifo_eviction=True, restart_empty=True)
        record()

        # Originals and current meshes are persistent. Checkpoints are opaque Python bytes.
        report["checkpoint"]["save_copy"] = dispatch("save_copy", {"relative_path": "h8-copy.blend"}, ctx)
        check(bpy.ops.wm.save_as_mainfile(filepath=str(RUN / "h8-main.blend")) == {"FINISHED"}, "Normal save failed")
        report["checkpoint"]["normal_save"] = True
        report["checkpoint"]["current_mesh_names"] = sorted(bpy.data.meshes.keys())
        report["status"] = "passed"
        record()
    except Exception:
        report["status"] = "failed"
        record()
        (RUN / "technical-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    return None


bpy.app.timers.register(run, first_interval=0.5)
