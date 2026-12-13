"""Sample world-space color on real GLB triangles after Array and Set Material."""
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

import bpy
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from h12_studio import restore_light_links

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"blender_addon"))
from blender_chatgpt_bridge.dispatcher import BridgeContext, dispatch
from blender_chatgpt_bridge.operations import exports

bpy.ops.wm.read_factory_settings(use_empty=True)
mat = bpy.data.materials.new("World X")
mat.use_nodes = True
tree = mat.node_tree
position = tree.nodes.new("ShaderNodeNewGeometry")
split = tree.nodes.new("ShaderNodeSeparateXYZ")
scale = tree.nodes.new("ShaderNodeMapRange")
scale.inputs["From Min"].default_value = -1
scale.inputs["From Max"].default_value = 7
ramp = tree.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (1,0,0,1)
ramp.color_ramp.elements[1].color = (0,0,1,1)
tree.links.new(position.outputs["Position"],split.inputs[0])
tree.links.new(split.outputs["X"],scale.inputs["Value"])
tree.links.new(scale.outputs[0],ramp.inputs[0])
tree.links.new(ramp.outputs[0],tree.nodes["Principled BSDF"].inputs["Base Color"])

cases = {"ArrayCopies":36,"Assigned":12,"Generated":12}
for i,name in enumerate(cases):
    bpy.ops.mesh.primitive_cube_add(location=(0,3*i,0))
    obj = bpy.context.object
    obj.name = name
    if i==0:
        obj.data.materials.append(mat)
        array = obj.modifiers.new("Copies","ARRAY")
        array.count = 3
        array.use_relative_offset = False
        array.use_constant_offset = True
        array.constant_offset_displace = (3,0,0)
        continue
    group = bpy.data.node_groups.new(name,"GeometryNodeTree")
    for direction in ("INPUT","OUTPUT"):
        group.interface.new_socket("Geometry",in_out=direction,socket_type="NodeSocketGeometry")
    source = group.nodes.new("NodeGroupInput" if i==1 else "GeometryNodeMeshCube")
    assign = group.nodes.new("GeometryNodeSetMaterial")
    assign.inputs["Material"].default_value = mat
    group.links.new(source.outputs[0],assign.inputs["Geometry"])
    group.links.new(assign.outputs[0],group.nodes.new("NodeGroupOutput").inputs[0])
    obj.modifiers.new(name,"NODES").node_group = group

bpy.ops.object.light_add(type="AREA")
light = bpy.context.object
collection = bpy.data.collections.new("Studio exclusions")
light.light_linking.receiver_collection = collection
collection.objects.link(obj)
collection.collection_objects[0].light_linking.link_state = "EXCLUDE"

with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch).resolve()
    ctx = BridgeContext(project_root=str(root))
    dispatch("start_export",dict(name="atlas",format="glb",operation_id=uuid4().hex,
             expected_session_id=str(uuid4()),texture_max_size=256),ctx)
    folder = root/"exports"/"atlas"
    exports.PROCESSES[folder].wait(timeout=180)
    status = exports.status(folder)
    assert status["state"]=="done",status
    report = status["report"]
    assert {row["object"] for row in report["baked"]}==set(cases),report
    assert report["light_links"]==[dict(light=light.name,kind="receiver_collection",
                                        object=obj.name,state="EXCLUDE")],report
    assert any("Studio exclusions" in msg for msg in report["simplifications"])
    assert len(bpy.data.objects["ArrayCopies"].modifiers)==1
    for name in cases:
        bpy.data.objects.remove(bpy.data.objects[name],do_unlink=True)
    bpy.ops.import_scene.gltf(filepath=str(folder/"atlas.glb"))
    assert not restore_light_links([light],bpy.context.scene.objects,report)
    assert list(collection.objects)==[bpy.data.objects["Generated"]]
    assert collection.collection_objects[0].light_linking.link_state=="EXCLUDE"
    for name,count in cases.items():
        obj = bpy.data.objects[name]
        mesh = obj.data
        assert len(mesh.loop_triangles)==count
        shader = obj.active_material.node_tree.nodes["Principled BSDF"]
        texture = shader.inputs["Base Color"].links[0].from_node
        links = texture.inputs["Vector"].links
        layer = mesh.uv_layers[links[0].from_node.uv_map] if links else mesh.uv_layers[0]
        image = texture.image
        w,h = image.size
        errors = []
        for tri in mesh.loop_triangles:
            uv = sum((layer.data[i].uv for i in tri.loops),Vector((0,0)))/3
            k = 4*(int(uv.y*h)*w+int(uv.x*w))
            rgb = image.pixels[k:k+3]
            if image.colorspace_settings.name=="sRGB" and not image.is_float:
                rgb = tuple(((v+.055)/1.055)**2.4 if v>.04045 else v/12.92 for v in rgb)
            x = (obj.matrix_world @ tri.center).x
            t = (x+1)/8
            errors.append(max(abs(a-b) for a,b in zip(rgb,(1-t,0,t))))
            assert errors[-1]<.04,(name,x,rgb,t)
        print("PASS",name,count,"max RGB error",max(errors))
