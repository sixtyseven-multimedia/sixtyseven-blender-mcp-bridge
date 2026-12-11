"""Run only in an explicitly isolated Blender GUI process with factory startup."""
import json
import os
from pathlib import Path
import sys
import traceback
from uuid import uuid4

import bpy

REPORT = Path(os.environ["H9_GUI_REPORT"])
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError

session = str(uuid4())
context = BridgeContext(temp_dir=str(REPORT.parent/"gui-previews"))


def probe():
    assert not bpy.app.background and bpy.context.window and not bpy.data.filepath
    scene = bpy.context.scene
    target = scene.objects["Cube"]
    other = target.copy()
    other.data = target.data.copy()
    other.name = "Isolated Active Context"
    scene.collection.objects.link(other)
    target.select_set(False)
    other.select_set(True)
    bpy.context.view_layer.objects.active = other
    area = next((area for area in bpy.context.window.screen.areas if area.type == "PROPERTIES"), None)
    assert area is not None

    def snapshot():
        return (bpy.context.view_layer.objects.active.name, bpy.context.mode,
                tuple(sorted(item.name for item in bpy.context.selected_objects)),
                tuple(item.select for item in target.data.vertices), tuple(item.hide for item in target.data.vertices),
                len(bpy.data.scenes), len(bpy.data.meshes), len(bpy.data.objects))

    def uv(action, old=None, **args):
        if old is not None:
            args.update(expected_mesh_revision=old["mesh_revision"],expected_session_id=session,operation_id=uuid4().hex)
        return dispatch("manage_uv",{"action":action,"object_name":target.name,**args},context)

    results = []
    for mode in ("EDIT","SCULPT","WEIGHT_PAINT"):
        assert bpy.ops.object.mode_set(mode=mode) == {"FINISHED"}
        before = snapshot()
        old = uv("list_layers")
        with bpy.context.temp_override(area=area, region=next(region for region in area.regions if region.type == "WINDOW")):
            try:
                uv("unwrap",old,method="smart_project")
            except BridgeError as error:
                assert error.code == "BLENDER_CONTEXT_ERROR", (error.code,error.details)
            else:
                raise AssertionError(f"Unwrap unexpectedly allowed context {mode}")
        assert snapshot() == before and uv("list_layers") == old
        bpy.ops.object.mode_set(mode="OBJECT")
        results.append(mode)
    before = snapshot()
    with bpy.context.temp_override(area=area,region=next(region for region in area.regions if region.type=="WINDOW")):
        old = uv("list_layers")
        result = uv("unwrap",old,method="smart_project")
        assert result["changed"] and snapshot() == before
    import blender_chatgpt_bridge as addon
    from blender_chatgpt_bridge import bridge_server

    for _ in range(2):
        addon.register()
        assert bpy.app.timers.is_registered(addon._auto_start)
        addon.unregister()
        assert not bpy.app.timers.is_registered(addon._auto_start)
    assert bridge_server.get_status()["status"] == "stopped"

    material = bpy.data.materials.new("GUI Test Material")
    before = snapshot()
    owned = lambda: tuple(len(getattr(bpy.data, name)) for name in ("materials","images","worlds","lights","cameras"))
    counts = owned()
    out = dispatch("render_preview", {"view_mode":"material","material_names":[material.name],
                   "width":64,"height":64,"samples":1,"format":"png"},context)
    assert out["statistics"]["materials"][0]["material_name"] == material.name
    assert snapshot() == before and owned() == counts
    return {"ok":True,"factory_startup":True,"timer_callback":True,"area":area.type,
            "refused_modes":results,"object_mode":"unwrap succeeded with context preserved",
            "material_preview_cleanup":True,"addon_registration_cycles":2,"bridge_started":False}


def timer():
    try:
        result = probe()
    except Exception:
        result = {"ok":False,"error":traceback.format_exc()}
    REPORT.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(timer,first_interval=0.6)
