"""Disposable H11 scenes only. No live bridge or user files."""
import base64
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.protocol import BridgeError
from blender_chatgpt_bridge.revision import object_revision

scratch = tempfile.TemporaryDirectory()
out = Path(os.environ.get("H11_OUTPUT", scratch.name))
out.mkdir(exist_ok=True, parents=True)
ctx = BridgeContext(temp_dir=scratch.name)
s = bpy.context.scene
objects = bpy.data.objects


def reset():
    for obj in list(objects):
        if obj.type not in ("LIGHT", "CAMERA"):
            objects.remove(obj, do_unlink=True)
    s.frame_set(1)
    s.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version < (5, 0) else "CYCLES"
    s.world.node_tree.nodes.get("Background").inputs[1].default_value = .45
    s.camera.location = (1.7,-3.3,1.4)
    s.camera.rotation_euler = (Vector((.35,0,0))-s.camera.location).to_track_quat("-Z","Y").to_euler()
    s.camera.data.lens = 60
    light = objects["Light"]
    light.location = (-1,-2,2)
    light.data.energy = 320


def box(name, pos, size, color=(.03,.22,.35,1)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    o.name = name
    for v in o.data.vertices:
        for i in range(3):
            v.co[i] *= size[i]
    o.data.update()
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    o.data.materials.append(mat)
    bpy.context.view_layer.update()
    return o


def call(kind, **args):
    return dispatch(kind, args, ctx)


def rev():
    return call("get_animation")["animation_revision"]


def edit(*ops, dry=False):
    return call("edit_animation", operation_id=uuid4().hex, expected_session_id=str(uuid4()),
                expected_animation_revision=rev(), ops=list(ops), validate_only=dry)


def axis(name, loc=(0,0,0), **kw):
    return dict(type="create_carrier", name=name, location=list(loc), **kw)


def channel(target, channel, *keys, **kw):
    return dict(type="set_channel", target=target, channel=channel,
                keys=[dict(frame=f,value=v,ease=e[0] if e else "linear") for f,v,*e in keys], **kw)


def attach(o, name):
    return dict(type="attach", object=dict(name=o.name, expected_object_revision=object_revision(o)), carrier=name)


def fails(code, func):
    try:
        func()
    except BridgeError as exc:
        assert exc.code == code, (exc.code, code, exc.details)
        return exc.details
    raise AssertionError(code)


def oracle(tag):
    path = Path(scratch.name)/(tag+".blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    subprocess.run([bpy.app.binary_path, "--background", "--factory-startup", "--disable-autoexec",
                    str(path), "--python-exit-code", "1", "--python", str(ROOT/"blender_tests/h11_oracle.py"),
                    "--", tag], check=True)


def sheet(tag, frames):
    settings = lambda: (s.camera, s.frame_current, s.render.resolution_x, s.render.filepath, rev())
    before = settings()
    result = call("render_preview", frames=frames, samples=3, width=1200, height=800, max_bytes=262144)
    assert before == settings()
    assert [c["frame"] for c in result["cells"]] == frames
    data = base64.b64decode(result["image_base64"])
    assert data.startswith(b"\xff\xd8") and len(data) <= 262144
    (out/(tag+".jpg")).write_bytes(data)


def flap():
    reset()
    door = box("Flap", (.395,0,0), (.79,.02,1.19), (.82,.22,.035,1))
    box("Back", (.395,.25,0), (.95,.05,1.33))
    for sign in (-1,1):
        box("Post"+str(sign), (.395+sign*.44,.12,0), (.06,.26,1.33))
        box("Rail"+str(sign), (.395,.12,sign*.64), (.82,.26,.06))
    start = door.matrix_world.copy()
    angle = -math.radians(100)
    ops = [dict(type="set_timeline", frame_start=1,frame_end=96,fps=24),
           axis("Pivot"), attach(door,"Pivot"),
           channel("Pivot","rotation.z",(1,0,"ease_in_out"),(36,angle,"constant"),(60,angle,"ease_in_out"),(96,0))]
    snapshot = lambda: (rev(),len(objects),len(bpy.data.actions),object_revision(door))
    before = snapshot()
    edit(*ops,dry=True)
    assert before == snapshot(),(before,snapshot())
    for dry in (True, False):
        assert fails("VALIDATION_ERROR", lambda: edit(*ops, axis("Pivot"),dry=dry))["operation_index"] == 4
        assert before == snapshot(),(before,snapshot())
    edit(*ops)
    assert door.matrix_world == start and not door.animation_data
    before = snapshot()
    fails("TIMELINE_CONFLICT",lambda: edit(channel("Pivot","location.x",(1,.5),(97,1))))
    assert before == snapshot(),(before,snapshot())
    fails("ANIMATED_CHANNEL",lambda: call("set_transform",name="Pivot",location=[1,0,0]))
    fails("ANIMATED_CHANNEL",lambda: call("duplicate_object",source_name="Pivot",new_name="Copy"))
    s.frame_set(4)
    fails("NOT_AT_REST_FRAME",lambda: edit(axis("Other")))
    s.frame_set(1)
    result = call("evaluate_animation",expected_animation_revision=rev(),objects=["Flap"],
                  frames=[1,36,60,96],pairs=[dict(a="Flap",b="Back")],continuity=True)
    assert result["rest_frame_restored"] and before == snapshot()
    assert all(p["pairs"][0]["clear"] for p in result["frames"]), result["frames"][0]["pairs"]
    oracle("A")
    sheet("A",[1,18,36,60,79,96])
    edit(axis("Wheel"), channel("Wheel","rotation.z",(1,0),(96,8*math.pi)))
    s.frame_set(96)
    assert abs(objects["Wheel"].rotation_euler.z-8*math.pi)<1e-5
    s.frame_set(1)
    edit(dict(type="remove_channel",target="Wheel",channel="rotation.z"))
    edit(dict(type="delete_carrier",name="Wheel"))
    box("Inside",(0,0,0),(.1,)*3)
    box("Outer",(0,0,0),(1,)*3)
    box("Touch",(1,0,0),(1,)*3)
    box("Near",(-1.0001,0,0),(1,)*3)
    hits = call("evaluate_animation", expected_animation_revision=rev(), frames=[1], objects=["Outer"],
                pairs=[dict(a="Outer",b=b) for b in ("Inside","Touch","Near")])["frames"][0]["pairs"]
    assert hits[0]["overlap"] and hits[1]["min_gap_m"] == 0 and abs(hits[2]["min_gap_m"]-.0001)<1e-6,hits
    cutter = box("Slot",(.4,0,0),(.1,.3,.2))
    read = lambda name: call("analyze_geometry",name=name)["revision"]
    call("boolean",name="Flap",operand_name="Slot",new_name="Cut",operation="difference",
         expected_revision=read("Flap"),operand_revision=read(cutter.name))
    assert call("analyze_geometry",name="Cut")["closed_oriented"]
    mod = door.modifiers.new("Edge","BEVEL")
    mod.width = .001
    assert call("get_object",name="Flap",modifiers="summary")["modifiers"][0]["supported"]
    door.modifiers.remove(mod)
    detached = attach(door,"Pivot")["object"]
    edit(dict(type="detach",object=detached))
    assert door.parent is None and door.matrix_world == start
    edit(attach(door,"Pivot"))
    parent = objects.new("Existing",None)
    s.collection.objects.link(parent)
    parent.rotation_euler.z = .6
    parent.scale = (2,3,1)
    edit(axis("Child",(1,2,3),parent=parent.name), channel("Child","visible",(1,1,"constant"),(4,0,"constant")))
    poses = call("evaluate_animation",expected_animation_revision=rev(),frames=[1,4],objects=["Child"])["frames"]
    expected = Vector((2*math.cos(.6)-6*math.sin(.6),2*math.sin(.6)+6*math.cos(.6),3))
    assert (Vector(poses[0]["objects"]["Child"]["world_location"])-expected).length < 1e-5
    assert not poses[1]["objects"]["Child"]["visible"]
    pivot = objects["Pivot"]
    pivot.animation_data.action.name = "External"
    fails("ANIMATION_FOREIGN",lambda: edit(ops[-1]))
    print("A OK",flush=True)


flap()
