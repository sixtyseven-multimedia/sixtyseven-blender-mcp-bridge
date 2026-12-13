"""Independent analytical checks in a fresh Blender with auto-execution disabled."""
import math
import random
import sys
import bpy
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

s = bpy.context.scene
objects = s.objects
assert not bpy.context.preferences.filepaths.use_scripts_auto_execute
assert all(d.driver.type != "SCRIPTED" for o in objects if o.animation_data for d in o.animation_data.drivers)


def tree(o):
    return BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons])


def order(n):
    seq = list(range(1,n+1))
    return seq+seq[::-1]+random.Random(11).sample(seq,n)


if sys.argv[-1] == "A":
    door = objects["Flap"]
    fixed = [tree(o) for o in objects if o.type == "MESH" and o != door]
    peak = 0
    for f in order(96):
        s.frame_set(f)
        t = min((f-1)/35,1,(96-f)/36)
        rotation = Matrix.Rotation(-math.radians(100)*(.5-.5*math.cos(math.pi*t)),4,"Z")
        for v in door.data.vertices:
            expected = rotation @ (v.co + objects["Flap"].location)
            peak = max(peak,(door.matrix_world @ v.co-expected).length)
        assert not any(tree(door).overlap(t) for t in fixed), f
        assert objects["Pivot"].matrix_world.translation.length < 1e-5
    assert peak < 1e-5,peak
    print("A max corner error m",peak)


if sys.argv[-1] == "B":
    rack, table = tree(objects["Rack"]), tree(objects["Platter"])
    samples = {}
    for f in order(96):
        s.frame_set(f)
        disc = objects["Disc"].matrix_world
        if f in samples:
            assert disc == samples[f]
        samples[f] = disc.copy()
        arm = tree(objects["Arm"])
        assert not arm.overlap(rack) and not arm.overlap(table)
        lift = objects["Lift"].location.z
        assert abs(objects["Dial"].rotation_euler.x-(.1+2*lift))<1e-5
        assert abs(objects["Swivel"].rotation_euler.z-math.pi*(-min(1,max(0,(f-20)/20))+min(1,max(0,(f-60)/20)))) < 1e-5
        if f >= 51:
            assert 0 < disc.translation.z-.02-.25 < .0002
            angle = -math.pi+max(f-52,0)*math.tau/24
            assert abs(disc[0][0]-math.cos(angle)) < 1e-5 and abs(disc[1][0]-math.sin(angle))<1e-5
        assert objects["Needle"].matrix_world.translation.z > .5 if f<=51 else True
    for f in (10,51):
        for other in (f-1,f+1):
            assert max(abs(a-b) for x,y in zip(samples[f],samples[other]) for a,b in zip(x,y)) < 1e-5
    s.frame_set(96)
    assert abs(objects["Needle"].matrix_world.translation.z-.3101)<1e-5
    print("B transfers, gap, rotation, driver and clearance passed")


if sys.argv[-1] == "C":
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    cam = s.camera
    light = objects["Light"].data
    worst = 0
    for f in order(65):
        s.frame_set(f)
        t,u = (f-1)/64,min(1,(f-1)/48)
        assert abs(light.energy-38*u)<1e-5
        for c,lo,hi in zip(light.color,(.35,.1,.05),(1,.45,.15)):
            assert abs(c-(lo+u*(hi-lo)))<1e-5
        assert abs(cam.data.lens-(43+5*t))<1e-5 and abs(cam.data.dof.focus_distance-(3.2-.2*t))<1e-5
        assert (cam.matrix_world.translation-Vector((-1+2*t,-3,.5))).length<1e-5
        for o in objects:
            if o.type == "MESH":
                assert min((o.matrix_world @ Vector(v)).y for v in o.bound_box)>-2.9 or max(
                    (o.matrix_world @ Vector(v)).z for v in o.bound_box)<-.8
        screen = world_to_camera_view(s,cam,objects["Aim"].matrix_world.translation)
        worst = max(worst,abs(screen.x-.5),abs(screen.y-.5))
        for i in range(3):
            tree = objects["Tube"+str(i)].material_slots[0].material.node_tree
            n = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
            expected = 6*max(0,min(1,(f-1-16*i)/16))
            assert abs(n.inputs["Emission Strength"].default_value-expected)<1e-5
            rgba = n.inputs["Emission Color"].default_value
            assert abs(rgba[2]-(.02+.2*t))<1e-5
            if i==1:
                assert abs(rgba[1]-(.08+.54*t))<1e-5
    assert worst<1e-5,worst
    print("C maximum center error",worst)

if sys.argv[-1] in ("D","E"):
    tag = sys.argv[-1]
    peak = 0
    initial = {}
    for f in order(71):
        s.frame_set(f)
        names = ["Word","Rule"] if tag == "E" else [f"Layer{i}" for i in range(5)]
        if f == 1 and not initial:
            initial = {name: objects[name].matrix_world.copy() for name in names}
        if f == 71:
            assert all(tuple(map(tuple,objects[name].matrix_world)) == tuple(map(tuple,initial[name])) for name in names)
        if tag == "D":
            t = min(1,(f-1)/30,(71-f)/30)
            for i in range(5):
                o = objects[f"Layer{i}"]
                expected = Matrix.Translation((0,0,(i-2)*(.21+.45*t)))
                peak = max(peak,max(abs(a-b) for x,y in zip(o.matrix_world,expected) for a,b in zip(x,y)))
                if i:
                    assert not tree(o).overlap(tree(objects[f"Layer{i-1}"]))
        else:
            t = max(0,1-abs(f-31)/30)
            angle = (-.55*min(1,(f-1)/20) + .9*min(1,max(0,(f-21)/20))
                     - .35*min(1,max(0,(f-41)/20)))
            base = Matrix.Rotation(angle,4,"Y") @ Matrix.Scale(1+.8*t,4)
            for name in ("Word","Rule"):
                expected = base @ Matrix.Rotation(math.pi/2,4,"X") if name == "Word" else base
                actual = objects[name].matrix_world
                peak = max(peak,max(abs(a-b) for x,y in zip(actual,expected) for a,b in zip(x,y)))
    assert peak < 1e-5,peak
    print(tag,"maximum matrix error",peak)

if sys.argv[-1] == "Visibility":
    for f in order(60):
        s.frame_set(f)
        hidden = 10 <= f < 20 or 30 <= f < 50
        for name in ("Part","Label","Stroke"):
            o = objects[name]
            assert o.hide_render == (hidden or name == "Stroke") and o.hide_viewport == hidden, (name,f)
    print("Visibility after reload verified in both directions and random order")
