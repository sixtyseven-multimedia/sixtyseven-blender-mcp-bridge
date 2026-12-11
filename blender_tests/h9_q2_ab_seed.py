"""Build the neutral, unshaded scene shared by both Q2 skill trial arms."""
from pathlib import Path
import sys
import bpy
import bmesh
from mathutils import Vector

assert bpy.app.background and not bpy.data.filepath
target = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
target.parent.mkdir(parents=True, exist_ok=True)
assert not target.exists() and target.name == "neutral-start.blend"
scene = bpy.context.scene
for obj in list(scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

def coupon(name, center, size):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1, calc_uvs=True)
    for vertex in bm.verts:
        for index in range(3):
            vertex.co[index] *= size[index]
    bmesh.ops.bevel(bm, geom=[*bm.verts, *bm.edges], offset=.035, segments=3, affect="EDGES")
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location = center

coupon("Calibration body", (-1.6,0,.62), (1.35,.8,1.24))
coupon("Calibration plate", (0,0,.64), (1.25,.25,1.24))
coupon("Calibration inset", (1.55,0,.65), (1.17,.23,1.24))
coupon("Calibration strip", (1.55,-.16,.33), (.78,.09,.11))
coupon("Neutral floor", (0,0,-.08), (9,9,.14))
data=bpy.data.cameras.new("Trial camera")
camera=bpy.data.objects.new(data.name,data)
scene.collection.objects.link(camera)
camera.location=(2.8,-8,3.8)
camera.rotation_euler=(Vector((0,0,.6))-camera.location).to_track_quat("-Z","Y").to_euler()
scene.camera=camera
for name,pos,power,scale in (("Key",(-3,-4,4),520,3.0),("Fill",(3,-2,3),220,2.1),("Rim",(0,3,3),275,3.0)):
    light=bpy.data.lights.new(name,"AREA")
    light.energy,light.size=power,scale
    obj=bpy.data.objects.new(name,light)
    scene.collection.objects.link(obj)
    obj.location=pos
    obj.rotation_euler=(-Vector(pos)).to_track_quat("-Z","Y").to_euler()
scene.render.engine="CYCLES"
scene.view_settings.view_transform="AgX"
scene.cycles.samples=16
bpy.ops.wm.save_as_mainfile(filepath=str(target))
