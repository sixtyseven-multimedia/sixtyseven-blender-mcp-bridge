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


if __name__ == "__main__" and "stage-only" not in sys.argv:
    flap()


def transfer(name,to,f,**kw):
    return dict(type="handover",carrier=name,to=to,frame=f,**kw)


def mechanism():
    reset()
    edit(axis("A"),axis("B",(1,0,0)),axis("Gauge"),channel("A","location.x",(1,0),(20,1)),
         transfer("Gauge","A",2),transfer("Gauge","B",20))
    positions = lambda: call("evaluate_animation",expected_animation_revision=rev(),frames=[20,2,20],
                             objects=["Gauge"])["frames"]
    samples = positions()
    assert abs(samples[0]["objects"]["Gauge"]["world_location"][0]-18/19)<1e-5, samples
    assert samples[0] == samples[2]
    pose = dict(location=[10,0,0],rotation_euler=[0,0,0])
    before = rev()
    fails("HANDOVER_DISCONTINUITY",lambda: edit(transfer("Gauge","A",21,local_pose=pose)))
    assert before == rev()
    result = edit(channel("A","location.x",(1,0),(20,2)))
    assert max(r["handover_gap_m"] for r in result["handovers"])<1e-5
    assert abs(positions()[0]["objects"]["Gauge"]["world_location"][0]-36/19)<1e-5
    # Move back through the same two carriers, then dock at the starting point.
    result = edit(axis("Dock"),channel("A","location.x",(1,0),(20,2),(40,2),(60,2/19)),
                  transfer("Gauge","A",35),transfer("Gauge","Dock",61))
    assert len(result["handovers"]) == 4
    s.frame_set(65)
    assert objects["Gauge"].matrix_world.translation.length < 1e-5
    s.frame_set(1)
    reset()
    s.camera.location = (2,-4,3.8)
    s.camera.rotation_euler = (Vector((0,.25,.35))-s.camera.location).to_track_quat("-Z","Y").to_euler()
    s.camera.data.lens = 48
    box("Rack",(-1,0,.12),(.75,.72,.24))
    box("Platter",(1,0,.125),(.75,.75,.25))
    arm = box("Arm",(-.5,0,.6),(1,.08,.08))
    jaw = box("Clamp",(-1,0,.46),(.12,.12,.28))
    needle = box("Needle",(1,.33,.56),(.08,.38,.04))
    bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.32,depth=.04,location=(-1,0,.3))
    disc = bpy.context.object
    disc.name = "Disc"
    marker = box("Marker",(-.8,0,.321),(.16,.035,.002))
    coupling = dict(type="couple",target="Dial",source="Lift",channel="rotation.x",
                    source_channel="location.z",factor=2.,offset=.1)
    result = edit(axis("Lift"),axis("Swivel",parent="Lift"),axis("Jaw",(-1,0,.3),parent="Swivel"),
                  axis("Record",(-1,0,.3)),axis("Table",(1,0,.2701)),axis("Stylus"),axis("Dial"),
                  attach(arm,"Swivel"),attach(jaw,"Jaw"),attach(disc,"Record"),attach(marker,"Record"),
                  attach(needle,"Stylus"),
                  channel("Lift","location.z",(1,0),(11,0),(20,.45),(40,.45),(50,-.0299),(52,-.0299),(60,.45)),
                  channel("Swivel","rotation.z",(1,0),(20,0),(40,-math.pi),(60,-math.pi),(80,0)),
                  channel("Table","rotation.z",(52,0),(76,math.tau),repeat="continue"),
                  channel("Stylus","location.z",(1,0),(70,0),(82,-.2499)),
                  coupling,transfer("Record","Jaw",10),
                  transfer("Record","Table",51,local_pose=dict(location=[0,0,0],rotation_euler=[0,0,-math.pi])))
    assert len(result["handovers"])==2 and all(max(x[k]["position_m"] for k in ("before","at","after"))<1e-5
                                                for x in result["handovers"]),result
    fails("COUPLING_CYCLE",lambda: edit(dict(coupling,target="Lift",source="Dial",channel="location.y",source_channel="rotation.x")))
    fails("REFERENCED_BY_ANIMATION",lambda: edit(dict(type="delete_carrier",name="Table")))
    edit(dict(type="uncouple",target="Dial",channel="rotation.x"),coupling)
    oracle("B")
    sheet("B",[1,10,20,30,40,51,65,88])
    print("B OK",result["handovers"],flush=True)


if __name__ == "__main__" and "stage-only" not in sys.argv:
    mechanism()


def stage():
    reset()
    s.world.node_tree.nodes.get("Background").inputs[1].default_value = .035
    camera = s.camera
    camera.location = (-1,-3,.5)
    lamp = objects["Light"]
    lamp.location = (0,-.55,.65)
    lamp.data.shadow_soft_size = .4
    box("Floor",(0,0,-.87),(7,6,.1))
    box("Backdrop",(0,.38,0),(6,.1,4))
    mat = bpy.data.materials.new("Amber")
    if not mat.node_tree:
        mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Emission Color"].default_value = (1,.12,.02,1)
    shader.inputs["Base Color"].default_value = (.025,.01,.01,1)
    for i,x in enumerate((-.52,0,.52)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=.088,depth=1.48,location=(x,0,0))
        tube = bpy.context.object
        tube.name = "Tube"+str(i)
        tube.data.materials.append(mat)
        for z in (-.77,.77):
            box("Cap",(x,0,z),(.23,.23,.08))
    emit = lambda i: channel("Tube"+str(i),"emission.strength",(1+16*i,0),(17+16*i,6),material_scope="own")
    count = lambda: (len(bpy.data.materials),len(bpy.data.actions),rev())
    original = count()
    edit(emit(0), dry=True)
    assert count() == original and mat.users == 3
    fails("VALIDATION_ERROR", lambda: edit(emit(0),axis("Tube0")))
    assert count() == original
    shared = channel("Tube2","emission.color.b",(1,.02),(65,.22),material_scope="shared")
    edit(shared)
    assert all(o.data.materials[0] == mat for o in (objects["Tube0"],objects["Tube1"],objects["Tube2"]))
    ops = [axis("Aim"),channel("Aim","location.x",(1,-.08),(65,.08)),
           channel(camera.name,"location.x",(1,-1),(65,1)),
           channel(camera.name,"camera.lens",(1,43),(65,48)),
           channel(camera.name,"camera.focus_distance",(1,3.2),(65,3)),
           dict(type="look_at",camera=camera.name,target="Aim",up="Y"),
           channel(lamp.name,"light.energy",(1,0),(49,38)),
           channel(lamp.name,"light.color.r",(1,.35),(49,1)),
           channel(lamp.name,"light.color.g",(1,.1),(49,.45)),
           channel(lamp.name,"light.color.b",(1,.05),(49,.15)),
           emit(0),emit(1),emit(2),
           channel("Tube1","emission.color.g",(1,.08),(65,.62),material_scope="own")]
    original = count()
    edit(*ops,dry=True)
    assert count() == original,(original,count())
    edit(*ops)
    assert len({objects["Tube"+str(i)].material_slots[0].material for i in range(3)}) == 3
    fails("REFERENCED_BY_ANIMATION",lambda:edit(dict(type="delete_carrier",name="Aim")))
    result = call("evaluate_animation",expected_animation_revision=rev(),frames=[1,17,33,49,65],
                  objects=[lamp.name,camera.name,"Tube0","Tube1","Tube2"])
    assert abs(result["frames"][-1]["objects"]["Tube1"]["values"]["emission.color.g"]-.62)<1e-5
    oracle("C")
    sheet("C",[1,9,17,33,49,65])
    print("C OK",flush=True)


if __name__ == "__main__":
    stage()
