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
