"""General animation examples D and E. Use only disposable factory scenes."""
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).parent))
from h11_test import (s, reset, edit, axis, attach, channel, call, fails, rev, oracle, sheet, transfer)


def finish(o, color):
    m = bpy.data.materials.new(o.name)
    if not m.node_tree:
        m.use_nodes = True
    shader = next(n for n in m.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color,1)
    shader.inputs["Metallic"].default_value = .38
    shader.inputs["Roughness"].default_value = .29
    o.data.materials.append(m)
    bpy.context.view_layer.update()


def studio(location, width):
    reset()
    s.camera.location = location
    s.camera.rotation_euler = (-Vector(location)).to_track_quat("-Z","Y").to_euler()
    s.camera.data.type = "ORTHO"
    s.camera.data.ortho_scale = width
    bg = s.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (.022,.046,.09,1)
    bg.inputs[1].default_value = .65
    lamp = s.objects["Light"]
    lamp.data.type = "AREA"
    lamp.location = (-1,-3,3)
    lamp.rotation_euler = (-lamp.location).to_track_quat("-Z","Y").to_euler()
    lamp.data.energy = 550
    lamp.data.size = 3
    bpy.context.view_layer.update()


def explode():
    studio((3,-5,2.4),4.4)
    plan = []
    for i, radius in enumerate((.92,.76,.62,.76,.92)):
        z = (i-2)*.21
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=radius, depth=.2, location=(0,0,z))
        o = bpy.context.object
        o.name = f"Layer{i}"
        finish(o, ((.025,.32,.49),(.95,.33,.045),(.7,.82,.97))[min(i,4-i)])
        name = f"Slide{i}"
        plan.extend([axis(name),attach(o,name),channel(name,"location.z",(1,0),(31,(i-2)*.45),(41,(i-2)*.45),(71,0))])
    edit(*plan)
    oracle("D")
    sheet("D",[1,16,31,41,56,71])


def ref(o):
    read = call("get_object",name=o.name,modifiers="summary")
    return dict(name=o.name,expected_object_revision=read["object_revision"])


def logo():
    studio((0,-5,0),4.8)
    bpy.ops.object.text_add(rotation=(math.pi/2,0,0))
    text = bpy.context.object
    text.name = "Word"
    text.data.body = "KINETIK"
    text.data.align_x = text.data.align_y = "CENTER"
    text.data.size = .48
    text.data.extrude = .025
    text.data.bevel_depth = .006
    finish(text,(.98,.48,.08))
    curve = bpy.data.curves.new("Underline","CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = .018
    spline = curve.splines.new("POLY")
    spline.points.add(1)
    for i,p in enumerate(spline.points):
        p.co = (i*1.6-.8,0,-.27,1)
    line = bpy.data.objects.new("Rule",curve)
    s.collection.objects.link(line)
    finish(line,(.07,.75,.9))
    edit(axis("Logo"),axis("Other"))
    for o in (text,line):
        old = ref(o)
        world = o.matrix_world.copy()
        o.location.x += .05
        bpy.context.view_layer.update()
        fails("REVISION_CONFLICT",lambda:edit(dict(type="attach",carrier="Logo",object=old)))
        o.location.x = world.translation.x
        bpy.context.view_layer.update()
        edit(dict(type="attach",carrier="Logo",object=ref(o)))
        assert o.matrix_world == world and o.parent == s.objects["Logo"], (o.name, o.parent, [list(r) for r in world],[list(r) for r in o.matrix_world])
        edit(dict(type="detach",object=ref(o)))
        assert o.matrix_world == world and not o.parent
        edit(dict(type="attach",carrier="Logo",object=ref(o)))
    before = rev()
    for bad in (0,-1,.0009,1001):
        fails("VALIDATION_ERROR",lambda:edit(channel("Logo","scale.x",(1,bad))))
    fails("UNSUPPORTED_CHANNEL",lambda:edit(dict(type="couple",target="Logo",channel="scale.x",
                                                 source="Other",source_channel="location.x",factor=1,offset=0)))
    edit(channel("Logo","scale.x",(1,.001),(41,1000)),dry=True)
    assert before == rev()
    edit(channel("Logo","scale.x",(1,2),(41,1)))
    edit(dict(type="remove_channel",target="Logo",channel="scale.x"))
    assert s.objects["Logo"].scale.x == 1
    motion = [channel("Logo","scale."+a,(1,1),(31,1.8),(61,1),(71,1)) for a in "xyz"]
    edit(*motion, channel("Logo","rotation.y",(1,0),(21,-.55),(41,.35),(61,0),(71,0)))
    for source,target in (("Logo","Other"),("Other","Logo")):
        fails("UNSUPPORTED_CHANNEL",lambda:edit(transfer(source,target,20)))
    result = call("evaluate_animation",expected_animation_revision=rev(),frames=[1,31,71],objects=["Logo"])
    assert abs(result["frames"][1]["objects"]["Logo"]["scale"][0]-1.8)<1e-5
    assert len(call("get_animation",targets=["Logo"])["objects"][0]["channels"]) == 4
    oracle("E")
    sheet("E",[1,16,31,41,51,71])


explode()
logo()
