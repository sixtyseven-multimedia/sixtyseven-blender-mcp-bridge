"""V6 only: render five fixed views in the GUI timer, then serve those images."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time
import traceback
from uuid import uuid4

import bpy
from mathutils import Vector

KIT = Path(__file__).resolve().parent
ROOT = KIT.parents[1]
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.bridge_server import BridgeController
from blender_chatgpt_bridge.protocol import BridgeError, MAX_PREVIEW_BYTES

PORT = 18766
RUN = Path(os.environ["H8_V6_RUN"]).resolve()
VIEWS = ("scene", "solid", "matcap", "wireframe", "solid_wire")
SIZE = 512
SAMPLES = 16
FOCUS = "V6 Fixture"
CAMERA = "V6 Camera"
CENTER = Vector((0, 0, 0))
ISO = Vector((4, -10, 4))
STUDIO = "clay_brown.exr"
CELLS = {(0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (3, 1),
         (0, 2), (1, 2), (2, 2), (0, 3), (1, 3)}
COLLECTIONS = ("scenes", "collections", "objects", "meshes", "cameras", "worlds", "materials")
RENDERS = {}


class InjectedFailure(Exception):
    """Fixed local fault after temporary scene setup and before rendering."""


def must(condition, message):
    if not condition:
        raise RuntimeError(message)


def evidence(filename, data):
    temporary = RUN / (filename + ".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(RUN / filename)


def camera(scene, name, direction):
    data = bpy.data.cameras.new(name)
    data.type = "ORTHO"
    data.ortho_scale = 6.3
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = CENTER + direction
    obj.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    scene.camera = obj
    return obj


def fixture_mesh():
    vertices = []
    indices = {}
    faces = []

    def face(corners):
        for corner in corners:
            if corner not in indices:
                indices[corner] = len(vertices)
                x, y, z = corner
                vertices.append((x - 2, (y - 0.5) * 0.65, z - 2))
        faces.append([indices[corner] for corner in corners])

    for x, z in sorted(CELLS):
        a, b = x + 1, z + 1
        face([(x, 0, z), (a, 0, z), (a, 0, b), (x, 0, b)])
        face([(x, 1, z), (x, 1, b), (a, 1, b), (a, 1, z)])
        if (x - 1, z) not in CELLS:
            face([(x, 0, z), (x, 0, b), (x, 1, b), (x, 1, z)])
        if (a, z) not in CELLS:
            face([(a, 0, z), (a, 1, z), (a, 1, b), (a, 0, b)])
        if (x, z - 1) not in CELLS:
            face([(x, 0, z), (x, 1, z), (a, 1, z), (a, 0, z)])
        if (x, b) not in CELLS:
            face([(x, 0, b), (a, 0, b), (a, 1, b), (x, 1, b)])
    mesh = bpy.data.meshes.new("V6 Fixture Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    return mesh


def configure_workbench(scene, *, light="STUDIO", background=(0.12, 0.13, 0.16)):
    scene.render.engine = "BLENDER_WORKBENCH"
    shade = scene.display.shading
    shade.light = light
    shade.color_type = "OBJECT"
    shade.background_type = "WORLD"
    shade.show_shadows = False
    shade.show_cavity = False
    shade.show_object_outline = False
    scene.display.render_aa = "16"
    scene.world.color = background
    scene.view_settings.view_transform = "Standard"


def make_source():
    scene = bpy.data.scenes.new("V6 Source")
    scene.world = bpy.data.worlds.new("V6 Source World")
    configure_workbench(scene, light="FLAT", background=(0.08, 0.12, 0.24))
    fixture = bpy.data.objects.new(FOCUS, fixture_mesh())
    fixture.color = (0.88, 0.62, 0.25, 1)
    scene.collection.objects.link(fixture)
    camera(scene, CAMERA, Vector((1.5, -12, 1.5)))
    scene.render.resolution_x = 640
    scene.render.resolution_y = 480
    scene.render.resolution_percentage = 75
    scene.render.filepath = "//v6-source-unchanged"
    scene.render.image_settings.file_format = "JPEG"
    bpy.context.window.scene = scene
    fixture.select_set(True)
    bpy.context.view_layer.objects.active = fixture
    return scene, fixture


def snapshot(scene, fixture):
    settings = scene.render
    shade = scene.display.shading
    cam = scene.camera
    return {
        "inventory": {key: sorted((item.name, item.as_pointer()) for item in getattr(bpy.data, key))
                      for key in COLLECTIONS},
        "window_scenes": sorted((win.as_pointer(), win.scene.as_pointer())
                                for win in bpy.context.window_manager.windows),
        "camera": (cam.as_pointer(), tuple(cam.location), tuple(cam.rotation_euler), cam.data.ortho_scale),
        "render": (settings.engine, settings.resolution_x, settings.resolution_y,
                   settings.resolution_percentage, settings.filepath, settings.film_transparent,
                   settings.image_settings.file_format, settings.image_settings.color_mode,
                   settings.image_settings.quality, scene.display.render_aa),
        "shading": (shade.light, shade.studio_light, shade.color_type, shade.background_type,
                    shade.show_shadows, shade.show_cavity, shade.show_object_outline,
                    tuple(scene.world.color), scene.view_settings.view_transform),
        "objects": sorted((item.name, item.as_pointer()) for item in scene.objects),
        "selection": (bpy.context.view_layer.objects.active.as_pointer(),
                      sorted(item.name for item in bpy.context.selected_objects), bpy.context.mode),
        "fixture": (tuple(fixture.color), tuple(tuple(row) for row in fixture.matrix_world),
                    [tuple(vertex.co) for vertex in fixture.data.vertices],
                    [tuple(poly.vertices) for poly in fixture.data.polygons],
                    tuple(modifier.name for modifier in fixture.modifiers)),
    }


def temporary_objects(scene, fixture, mode, owned):
    world = bpy.data.worlds.new("V6 Temporary World")
    owned.append((bpy.data.worlds, world))
    scene.world = world
    configure_workbench(scene, light="MATCAP" if mode == "matcap" else "STUDIO")
    if mode == "matcap":
        available = {light.name for light in bpy.context.preferences.studio_lights if light.type == "MATCAP"}
        must(STUDIO in available, "Fixed Matcap missing")
        scene.display.shading.studio_light = STUDIO
    cam = camera(scene, "V6 Temporary Camera", ISO)
    owned.extend(((bpy.data.cameras, cam.data), (bpy.data.objects, cam)))
    mesh = fixture.data.copy()
    owned.append((bpy.data.meshes, mesh))
    body = bpy.data.objects.new("V6 Temporary Body", mesh)
    owned.append((bpy.data.objects, body))
    scene.collection.objects.link(body)
    body.color = (0.38, 0.67, 0.92, 1)
    if mode in {"wireframe", "solid_wire"}:
        wire = body
        if mode == "solid_wire":
            wire = bpy.data.objects.new("V6 Temporary Wire", mesh)
            owned.append((bpy.data.objects, wire))
            scene.collection.objects.link(wire)
            wire.color = (0.025, 0.035, 0.05, 1)
        modifier = wire.modifiers.new("V6 Wire", "WIREFRAME")
        modifier.thickness = 0.025
        modifier.offset = 1.0
        modifier.use_boundary = True
        modifier.use_replace = True


def capture(source, fixture, mode, *, fault=False):
    must(threading.current_thread() is threading.main_thread() and not bpy.app.background,
         "Render outside isolated GUI main thread")
    owned = []
    scene = source.copy() if mode == "scene" else bpy.data.scenes.new("V6 Temporary Scene")
    target = RUN / (mode + ".png")
    started = time.monotonic()
    try:
        if mode != "scene":
            temporary_objects(scene, fixture, mode, owned)
        if fault:
            must(len(scene.objects) >= 2 and scene.camera is not None, "Fault was injected before setup")
            raise InjectedFailure()
        settings = scene.render
        settings.resolution_x = settings.resolution_y = SIZE
        settings.resolution_percentage = 100
        settings.filepath = str(target)
        settings.image_settings.file_format = "PNG"
        settings.image_settings.color_mode = "RGB"
        settings.film_transparent = False
        must(bpy.ops.render.render(scene=scene.name, write_still=True) == {"FINISHED"}, "Render did not finish")
        data = target.read_bytes()
        must(data.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II", data[16:24]) == (SIZE, SIZE),
             "Wrong PNG signature or dimensions")
        must(len(data) <= MAX_PREVIEW_BYTES, "Preview exceeds UI size limit")
        image = bpy.data.images.load(str(target), check_existing=False)
        try:
            # At least 1% of sampled pixels must differ from the background.
            pixels = image.pixels[:]
            background = pixels[:3]
            coverage = sum(max(abs(pixels[i + c] - background[c]) for c in range(3)) > 0.04
                           for i in range(0, len(pixels), 64)) / (len(pixels) // 64)
            must(0.01 < coverage < 0.85, "Preview appears blank or fills the canvas")
        finally:
            bpy.data.images.remove(image)
        elapsed = round((time.monotonic() - started) * 1000)
        return {
            "mime_type": "image/png", "width": SIZE, "height": SIZE, "byte_size": len(data),
            "render_duration_ms": elapsed, "image_base64": base64.b64encode(data).decode("ascii"),
        }, {"view_mode": mode, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "elapsed_ms": elapsed, "sampled_coverage": round(coverage, 3)}
    finally:
        bpy.data.scenes.remove(scene)
        for collection, item in reversed(owned):
            collection.remove(item)


class PreviewBridge(BridgeController):
    """Only serve verified captures of the fixed fixture. No scene operations."""

    def __init__(self, source, fixture, baseline, token):
        super().__init__(PORT, token, str(RUN), 10, 30, "bridge-audit.jsonl")
        self.source = source
        self.fixture = fixture
        self.baseline = baseline
        self.calls = {mode: 0 for mode in VIEWS}
        self.queue_timer = self._queue_tick

    def _ensure_timer(self):
        if not bpy.app.timers.is_registered(self.queue_timer):
            bpy.app.timers.register(self.queue_timer, first_interval=0.05)

    def _unregister_timer(self):
        if bpy.app.timers.is_registered(self.queue_timer):
            bpy.app.timers.unregister(self.queue_timer)

    def _queue_tick(self):
        if self.status != "running":
            return None
        self.execute_pending()
        return 0.05

    def execute_pending(self):
        return self.queue.execute_pending(self.dispatch)

    def dispatch(self, operation, args):
        if operation == "_v6_local_queue_probe":
            must(threading.current_thread() is threading.main_thread()
                 and not bpy.app.background, "Queue probe did not run in the GUI main thread")
            must(snapshot(self.source, self.fixture) == self.baseline, "Queue probe found source changes")
            return {"gui_main_thread": True, "source_unchanged": True, "served_captures": sum(self.calls.values())}
        if operation != "render_preview":
            raise BridgeError("UNSUPPORTED_OPERATION", "Only the V6 fixture preview is available.")
        mode = args.get("camera_name", "").removeprefix("V6 captured ")
        if mode not in RENDERS or any(args[key] != value for key, value in
                                     {"format": "png", "width": SIZE, "height": SIZE, "samples": SAMPLES}.items()):
            raise BridgeError("VALIDATION_ERROR", "Select an allowed V6 capture with its fixed dimensions.")
        if snapshot(self.source, self.fixture) != self.baseline:
            raise BridgeError("RENDER_FAILED", "V6 source changed after technical verification.")
        if sum(max(0, count - 1) for count in self.calls.values()) + int(self.calls[mode] > 0) > 3:
            raise BridgeError("VALIDATION_ERROR", "V6 repetition budget exhausted.")
        self.calls[mode] += 1
        evidence("delivery-counts.json", self.calls)
        return RENDERS[mode]


def verified_capture_set():
    previous = Path(os.environ["H8_V6_PREVIOUS_RUN"]).resolve()
    must(previous.parent == RUN.parent and previous != RUN, "Capture run outside V6 test root")
    report = json.loads((previous / "technical.json").read_text(encoding="utf-8"))
    must(report["status"] == "ready" and report["gui_timer"] and report["injected_failure_restored"]
         and report["blender"] == bpy.app.version_string and report["background"] is False
         and tuple(view["view_mode"] for view in report["views"]) == VIEWS,
         "Previous GUI capture evidence incomplete")
    for view in report["views"]:
        mode = view["view_mode"]
        data = (previous / (mode + ".png")).read_bytes()
        must(view["restored"] and hashlib.sha256(data).hexdigest() == view["sha256"]
             and len(data) == view["bytes"] and len(data) <= MAX_PREVIEW_BYTES,
             f"Capture evidence mismatch: {mode}")
        RENDERS[mode] = {
            "mime_type": "image/png", "width": SIZE, "height": SIZE, "byte_size": len(data),
            "render_duration_ms": view["elapsed_ms"], "image_base64": base64.b64encode(data).decode("ascii"),
        }
    return previous, report["views"]


def check_queue(bridge, report):
    job = bridge.queue.submit(str(uuid4()), "_v6_local_queue_probe", {}, False)
    started = time.monotonic()

    def verify():
        if not job.event.is_set() and time.monotonic() - started < 5:
            return 0.05
        response = job.response or {}
        result = response.get("result") or {}
        passed = response.get("ok") is True and result == {
            "gui_main_thread": True, "source_unchanged": True, "served_captures": 0,
        }
        report.update(status="ready" if passed else "failed", port=PORT,
                      queue_probe=result, queue_elapsed_ms=round((time.monotonic() - started) * 1000))
        evidence("technical.json", report)
        if not passed:
            bridge.stop()
        return None

    bpy.app.timers.register(verify, first_interval=0.1)


def run_check():
    report = {"blender": bpy.app.version_string, "background": bpy.app.background,
              "gui_timer": True, "pid": os.getpid(), "views": []}
    try:
        must(not bpy.app.background and bpy.context.window is not None and not bpy.data.filepath,
             "V6 requires a factory-startup GUI")
        for category, folder in (("CONFIG", "config"), ("SCRIPTS", "scripts"), ("DATAFILES", "datafiles")):
            must(Path(bpy.utils.user_resource(category)).resolve() == RUN / folder, "Profile is not isolated")
        source, fixture = make_source()
        baseline = snapshot(source, fixture)
        try:
            capture(source, fixture, "solid_wire", fault=True)
        except InjectedFailure:
            must(snapshot(source, fixture) == baseline, "Injected failure changed the source or left data")
            must(not (RUN / "solid_wire.png").exists(), "Injected failure rendered an image")
            report["injected_failure_restored"] = True
        else:
            raise RuntimeError("The fixed fault did not occur")
        previous = os.environ.get("H8_V6_PREVIOUS_RUN")
        if previous:
            previous_run, report["views"] = verified_capture_set()
            report["reused_captures_from"] = str(previous_run)
        else:
            for mode in VIEWS:
                response, view = capture(source, fixture, mode)
                must(snapshot(source, fixture) == baseline, f"Source or data inventory changed after {mode}")
                view["restored"] = True
                RENDERS[mode] = response
                report["views"].append(view)
                evidence("technical.json", report)
        must(len({view["sha256"] for view in report["views"]}) == len(VIEWS), "Captured views are not distinct")
        token_path = Path(os.environ["H8_V6_TOKEN_FILE"])
        token = token_path.read_text(encoding="utf-8").strip()
        bridge = PreviewBridge(source, fixture, baseline, token)
        bridge.start()
        check_queue(bridge, report)
    except Exception as exc:
        report.update(status="failed", failure=type(exc).__name__)
        evidence("technical.json", report)
        (RUN / "technical-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    return None


bpy.app.timers.register(run_check, first_interval=0.4)
